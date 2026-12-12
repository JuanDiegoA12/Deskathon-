"""Normalize reports supplied by authorized, isolated scanner adapters."""

from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import PurePosixPath
import re
from time import monotonic
from typing import Annotated, Protocol
from uuid import UUID

from pydantic import Field, StrictBool

from .contracts import Contract, ScanFinding, ScanReport, ScanSeverity, ScanTool, Sha256, TestRequest, Text
from .security import CREDENTIALS

_TOOLS: tuple[ScanTool, ...] = ("bandit", "pip-audit", "gitleaks", "semgrep")
_MAX_REPORT = 1_048_576
_MAX_FINDINGS = 256
_MAX_TIMEOUT = 120
_VERSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9.()+_-]{0,47}")
_PATH = re.compile(r"[A-Za-z0-9_.\-/]{1,180}")
_SEVERITIES: dict[str, ScanSeverity] = {
    "LOW": "low", "INFO": "low", "MEDIUM": "medium", "WARNING": "medium",
    "HIGH": "high", "ERROR": "high", "CRITICAL": "critical",
}


class ScanRequest(Contract):
    project_id: UUID
    operation_id: UUID
    tool: ScanTool
    artifact_ref: Text
    artifact_sha256: Sha256
    timeout_seconds: Annotated[float, Field(gt=0, le=_MAX_TIMEOUT, allow_inf_nan=False)]


class RawScan(Contract):
    artifact_sha256: Sha256
    request: ScanRequest | None = None
    completed: StrictBool = False
    version: str | None = None
    output: str | None = None


class Scanner(Protocol):
    def __call__(self, request: ScanRequest) -> RawScan: ...


@dataclass(frozen=True)
class ScanBinding:
    scan: Scanner | None = None
    required: bool = False
    applicable: bool = True
    timeout_seconds: float = 30
    revision: str = "1"

    def __post_init__(self) -> None:
        if type(self.required) is not bool or type(self.applicable) is not bool:
            raise ValueError("Declara explícitamente la política del escáner.")
        if self.required and not self.applicable:
            raise ValueError("Un escáner obligatorio debe ser aplicable.")
        if not isinstance(self.revision, str) or not _VERSION.fullmatch(self.revision):
            raise ValueError("Revisión de política inválida.")
        if type(self.timeout_seconds) not in (int, float) or not 0 < self.timeout_seconds <= _MAX_TIMEOUT:
            raise ValueError("Plazo de escaneo fuera de rango.")
        if self.scan is not None and not callable(self.scan):
            raise ValueError("El escáner autorizado debe ser invocable.")


def _unique_json(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Claves repetidas en el informe.")
    return result


def _path(value: object) -> str | None:
    if (
        not isinstance(value, str) or not _PATH.fullmatch(value)
        or value.startswith("/") or ".." in PurePosixPath(value).parts or CREDENTIALS.search(value)
    ):
        return None
    return value


def _finding(rule: str, severity: str, path: object = None, line: object = None) -> ScanFinding:
    if not isinstance(rule, str) or CREDENTIALS.search(rule):
        raise ValueError("Regla inválida.")
    return ScanFinding(
        rule_id=rule, severity=_SEVERITIES.get(severity.upper(), "high"),
        path=_path(path), line=line if type(line) is int and 0 < line <= 1_000_000 else None,
    )


def _normalize(tool: ScanTool, output: str) -> tuple[ScanFinding, ...]:
    if len(output.encode("utf-8")) > _MAX_REPORT:
        raise ValueError("Informe demasiado grande.")
    data = json.loads(output, object_pairs_hook=_unique_json)
    if tool == "pip-audit":
        dependencies = data["dependencies"]
        if not isinstance(dependencies, list):
            raise ValueError("Dependencias inválidas.")
        findings = []
        for item in dependencies:
            if "skip_reason" in item or not isinstance(item["vulns"], list):
                raise ValueError("Auditoría incompleta.")
            findings.extend(_finding(vuln["id"], "HIGH") for vuln in item["vulns"])
            if len(findings) > _MAX_FINDINGS:
                raise ValueError("Demasiados hallazgos.")
        return tuple(findings)
    if tool == "gitleaks":
        if not isinstance(data, list) or len(data) > _MAX_FINDINGS:
            raise ValueError("Informe Gitleaks inválido.")
        return tuple(_finding(item["RuleID"], "HIGH", item.get("File"), item.get("StartLine")) for item in data)
    if data["errors"] != [] or not isinstance(data["results"], list) or len(data["results"]) > _MAX_FINDINGS:
        raise ValueError("Auditoría incompleta.")
    if tool == "bandit":
        return tuple(
            _finding(item["test_id"], item["issue_severity"], item.get("filename"), item.get("line_number"))
            for item in data["results"]
        )
    return tuple(
        _finding(item["check_id"], item["extra"]["severity"], item.get("path"), item.get("start", {}).get("line"))
        for item in data["results"]
    )


class ScannerRegistry:
    def __init__(self, bindings: Mapping[ScanTool, ScanBinding] | None = None):
        self._bindings = dict(bindings or {})
        if set(self._bindings) - set(_TOOLS):
            raise ValueError("Escáner no reconocido.")

    def policy_digest(self) -> str:
        policy = []
        for tool in _TOOLS:
            binding = self._bindings.get(tool, ScanBinding())
            policy.append((tool, binding.required, binding.applicable, binding.scan is not None,
                           binding.timeout_seconds, binding.revision))
        return sha256(json.dumps(policy, separators=(",", ":")).encode("utf-8")).hexdigest()

    def audit(
        self, request: TestRequest, seals: Mapping[str, str], max_seconds: float,
    ) -> tuple[ScanReport, ...]:
        deadline = monotonic() + max_seconds
        if set(seals) != set(request.artifact_refs):
            raise ValueError("Las huellas deben coincidir con las referencias del intento.")
        return tuple(
            self._audit_one(tool, self._bindings.get(tool, ScanBinding()), request, ref, seals[ref], deadline)
            for ref in request.artifact_refs for tool in _TOOLS
        )

    @staticmethod
    def _audit_one(tool, binding, request, ref, digest, deadline) -> ScanReport:
        identity = dict(tool=tool, artifact_ref=ref, artifact_sha256=digest, required=binding.required)
        if not binding.applicable:
            return ScanReport(**identity, status="not_applicable", evidence="Fuera de la política autorizada.")
        remaining = min(deadline - monotonic(), binding.timeout_seconds)
        unavailable = ScanReport(**identity, status="not_run", evidence="El adaptador no aportó evidencia verificable.")
        if binding.scan is None or remaining <= 0:
            return unavailable
        check = ScanRequest(
            project_id=request.project_id, operation_id=request.operation_id, tool=tool,
            artifact_ref=ref, artifact_sha256=digest, timeout_seconds=remaining,
        )
        call_deadline = monotonic() + remaining
        try:
            raw = RawScan.model_validate(binding.scan(check))
            if (
                monotonic() > call_deadline or not raw.completed
                or raw.request != check or raw.artifact_sha256 != digest
                or raw.output is None or raw.version is None or not _VERSION.fullmatch(raw.version)
                or CREDENTIALS.search(raw.version)
            ):
                return unavailable
            findings = _normalize(tool, raw.output)
        except Exception:
            return unavailable
        return ScanReport(
            **identity, version=raw.version, status="failed" if findings else "passed",
            evidence="Informe estructurado vinculado a la huella del candidato.",
            findings=findings,
        )
