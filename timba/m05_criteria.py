"""Validate candidate behavior with operator-authored cases inside the runtime sandbox."""

import json
from collections.abc import Iterable
from hashlib import sha256
from pathlib import Path
from time import monotonic
from typing import Annotated, Protocol
from uuid import UUID, uuid5

from pydantic import Field, ValidationError, model_validator

from timba.contracts import (
    AgentRole, Contract, ErrorCode, JsonData, RuntimeFailure, SecurityControlId, SecurityEvidence,
    Stage, TestRequest, TestRunner, Text, ValidationResult,
    operation_id_for,
)
from timba.runtime.artifacts import ArtifactStore, safe_path
from timba.runtime.core import Operations, failure, remaining
from timba.runtime.process import ProcessResult
from timba.specialized import AcceptanceCriterion, Blueprint, CriterionId, SoftwareFormat
from timba.security import SecurityProfile, profile_for, report_for, security_approved
from timba.storage import ProjectNotFound, SQLiteStore


class ProbeCase(Contract):
    """A trusted Python CLI invocation with exact expected process observations."""

    name: Text
    entrypoint: Text
    args: tuple[str, ...] = ()
    stdout: str = ""
    stdout_json: JsonData | None = None
    stderr: str = ""
    exit_code: Annotated[int, Field(ge=0, le=124)] = 0
    security_controls: tuple[SecurityControlId, ...] = ()


    @model_validator(mode="after")
    def one_stdout_expectation(self):
        if "artifact_integrity" in self.security_controls:
            raise ValueError("El núcleo verifica la integridad del artefacto.")
        if self.stdout and self.stdout_json is not None:
            raise ValueError("Usa texto exacto o un objeto JSON esperado para stdout.")
        return self


class CriterionProbe(Contract):
    """Cases that the operator has reviewed for one specific acceptance criterion."""

    criterion_id: CriterionId | None = None
    description: Text
    verification: Text
    cases: Annotated[tuple[ProbeCase, ...], Field(min_length=1)]
    format: SoftwareFormat = SoftwareFormat.CLI


class Sandbox(Protocol):
    def run(self, workspace: Path, args: list[str], timeout: float) -> ProcessResult: ...


class CriterionTestRunner:
    def __init__(
        self, validator: TestRunner, store: ArtifactStore, sandbox: Sandbox,
        project_store: SQLiteStore, probes: Iterable[CriterionProbe] = (), *, require_security: bool = False,
    ):
        self.validator = validator
        self.store = store
        self.sandbox = sandbox
        self.project_store = project_store
        self.operations = Operations()
        self.require_security = require_security
        self._security_by_format: dict[SoftwareFormat, set[SecurityControlId]] = {}
        self.legacy_probes: dict[tuple[SoftwareFormat, str, str], CriterionProbe] = {}
        self.authorized_probes: dict[SoftwareFormat, dict[str, CriterionProbe]] = {}
        for probe in probes:
            self._security_by_format.setdefault(probe.format, set()).update(
                control for case in probe.cases for control in case.security_controls
            )
            if probe.criterion_id is None:
                key = (probe.format, probe.description, probe.verification)
                if key in self.legacy_probes:
                    raise ValueError("Hay una sonda duplicada para el mismo criterio.")
                self.legacy_probes[key] = probe
                continue
            by_id = self.authorized_probes.setdefault(probe.format, {})
            key_id = probe.criterion_id.casefold()
            if key_id in by_id:
                raise ValueError("Hay una sonda duplicada para el mismo formato e ID.")
            by_id[key_id] = probe
        if self.legacy_probes and self.authorized_probes:
            raise ValueError("Usa un catálogo de IDs o sondas antiguas dentro de un despliegue.")

    def acceptance_catalog(self) -> dict[SoftwareFormat, tuple[AcceptanceCriterion, ...]]:
        return {
            format: tuple(
                AcceptanceCriterion(id=probe.criterion_id, description=probe.description, verification=probe.verification)
                for probe in probes.values()
            )
            for format, probes in self.authorized_probes.items()
        }

    def security_by_format(self) -> dict[SoftwareFormat, tuple[SecurityControlId, ...]]:
        return {format: tuple(sorted(ids)) for format, ids in self._security_by_format.items()}

    def _profile(self, blueprint: Blueprint) -> SecurityProfile:
        recorded = blueprint.security_profile
        extra = self._security_by_format.get(blueprint.format, set()).union(
            recorded.required_ids if recorded else (),
        )
        return profile_for(blueprint.format, public=False, extra=tuple(sorted(extra)))

    def test(self, request: TestRequest) -> ValidationResult:
        deadline = monotonic() + request.timeout_seconds
        blueprint = self._bound_blueprint(request)
        return self.operations.run(
            request, request.operation_id, deadline, lambda: self._test(request, blueprint, deadline),
        )

    def _bound_blueprint(self, request: TestRequest) -> Blueprint:
        try:
            state = self.project_store.get(request.project_id)
        except ProjectNotFound:
            raise failure(ErrorCode.INVALID_INPUT, "El proyecto no tiene un intento de validación.") from None
        if state.stage == Stage.CANCELLED:
            raise failure(ErrorCode.CANCELLED, "Proyecto cancelado.")
        candidate_stage = Stage.REPAIRING if state.repairs else Stage.BUILDING
        candidate_role = AgentRole.REPAIRER if state.repairs else AgentRole.BUILDER
        candidate = state.results.get(candidate_role)
        if (
            state.stage != Stage.VALIDATING
            or request.operation_id != operation_id_for(state.id, Stage.VALIDATING, state.repairs)
            or candidate is None or not candidate.ok or candidate.role != candidate_role
            or candidate.operation_id != operation_id_for(state.id, candidate_stage, state.repairs)
            or request.artifact_refs != candidate.artifact_refs
        ):
            raise failure(ErrorCode.INVALID_INPUT, "La validación no corresponde al intento y artefactos vigentes.")
        architect = state.results.get(AgentRole.ARCHITECT)
        if architect is None or not architect.ok or architect.role != AgentRole.ARCHITECT:
            raise failure(ErrorCode.INVALID_OUTPUT, "El proyecto no tiene un blueprint verificable.")
        try:
            return Blueprint.model_validate(architect.outputs)
        except ValidationError:
            raise failure(ErrorCode.INVALID_OUTPUT, "El proyecto no tiene un blueprint verificable.") from None

    def _check_cancelled(self, project_id: UUID) -> None:
        if self.project_store.get(project_id).stage == Stage.CANCELLED:
            raise failure(ErrorCode.CANCELLED, "Proyecto cancelado.")

    def _select_cases(self, blueprint: Blueprint) -> tuple[dict[str, tuple[ProbeCase, ...]], list[str]]:
        cases_by_criterion = {}
        missing = []
        authorized = self.authorized_probes.get(blueprint.format, {})
        for criterion in blueprint.acceptance_criteria:
            if self.authorized_probes:
                probe = authorized.get(criterion.id.casefold())
            else:
                probe = self.legacy_probes.get((blueprint.format, criterion.description, criterion.verification))
            if probe is None:
                missing.append(f"{criterion.id}: requiere validación adicional. No hay una sonda autorizada.")
            else:
                cases_by_criterion[criterion.id] = probe.cases
        selected = {criterion.id.casefold() for criterion in blueprint.acceptance_criteria}
        missing.extend(
            f"{probe.criterion_id}: requiere validación adicional. El blueprint omitió un criterio obligatorio."
            for key, probe in authorized.items() if key not in selected
        )
        return cases_by_criterion, missing

    def coverage_issues(self, blueprint: Blueprint) -> list[str]:
        cases_by_criterion, missing = self._select_cases(blueprint)
        if self.require_security:
            missing.extend(self._missing_security(self._profile(blueprint), cases_by_criterion))
        return missing

    @staticmethod
    def _missing_security(profile: SecurityProfile, cases_by_criterion: dict[str, tuple[ProbeCase, ...]]) -> list[str]:
        covered = {"artifact_integrity"}
        covered.update(
            control for cases in cases_by_criterion.values() for case in cases for control in case.security_controls
        )
        return [
            f"{control}: falta una sonda de seguridad independiente autorizada."
            for control in sorted(profile.required_ids - covered)
        ]

    def _seals(self, request: TestRequest, workspaces: list[Path], deadline: float) -> dict[str, str]:
        from .m05_artifacts import artifact_zip

        digests = {}
        for ref, root in zip(request.artifact_refs, workspaces, strict=True):
            self._check_cancelled(request.project_id)
            remaining(deadline)
            try:
                content = artifact_zip(root)
            except (OSError, RuntimeFailure, ValueError):
                raise ValueError("El candidato no cumple la política de archivos.") from None
            digests[ref] = sha256(content).hexdigest()
        return digests

    def _test(self, request: TestRequest, blueprint: Blueprint, deadline: float) -> ValidationResult:
        cases_by_criterion, missing = self._select_cases(blueprint)
        profile = self._profile(blueprint) if self.require_security else None
        observations: dict[SecurityControlId, SecurityEvidence] = {}
        seals = {}
        workspaces = []
        if profile:
            missing.extend(self._missing_security(profile, cases_by_criterion))
        if missing:
            return ValidationResult(
                passed=False, checks=missing, security=report_for(profile, observations, {}) if profile else None,
            )
        if profile:
            workspaces = [self.store.resolve(request.project_id, ref) for ref in request.artifact_refs]
            try:
                seals = self._seals(request, workspaces, deadline)
            except (OSError, ValueError):
                return ValidationResult(
                    passed=False, repairable=True,
                    checks=["El candidato no cumple las condiciones de integridad y descarga."],
                    security=report_for(profile, {
                        "artifact_integrity": _record_integrity(False),
                    }, {}),
                )

        # Keep the delegate request stable on retry and leave time for the criterion cases.
        base_timeout = request.timeout_seconds / 2
        if remaining(deadline) <= base_timeout:
            raise failure(ErrorCode.TIMEOUT, "Tiempo de validación agotado.", True)
        base_request = request.model_copy(update={
            "operation_id": uuid5(request.operation_id, "m05-validator"),
            "timeout_seconds": base_timeout,
        }, deep=True)
        base = self.validator.test(base_request)
        self._check_cancelled(request.project_id)
        remaining(deadline)
        if not base.passed:
            if profile:
                return base.model_copy(update={"security": report_for(profile, observations, {})})
            return base

        if not profile:
            workspaces = [self.store.resolve(request.project_id, ref) for ref in request.artifact_refs]
        checks = []
        problems = []
        for criterion_id, cases in cases_by_criterion.items():
            passed = []
            for case in cases:
                matched = all(self._matches(root, case, deadline, request.project_id) for root in workspaces)
                if matched:
                    passed.append(case.name)
                else:
                    problems.append(f"{criterion_id}: el caso {case.name} no produjo el resultado esperado.")
                if profile:
                    for control in case.security_controls:
                        previous = observations.get(control)
                        if previous is None or previous.result == "passed" and not matched:
                            observations[control] = SecurityEvidence(
                                control_id=control, applicable=True, severity="high",
                                result="passed" if matched else "failed",
                                evidence=(f"Sonda autorizada del criterio {criterion_id}: {case.name}."),
                                limitation="La observación cubre el caso y la versión evaluados.",
                            )
            if len(passed) == len(cases):
                names = ", ".join(passed)
                checks.append(f"{criterion_id}: casos aprobados en el sandbox ({names}).")
        report = None
        if profile:
            try:
                unchanged = self._seals(request, workspaces, deadline) == seals
            except (OSError, ValueError):
                unchanged = False
            observations["artifact_integrity"] = _record_integrity(unchanged)
            report = report_for(profile, observations, seals if unchanged else {})
            if not unchanged:
                return ValidationResult(
                    passed=False, checks=["El candidato cambió durante la validación."], security=report,
                )
            if not problems and not security_approved(profile, report, request.artifact_refs):
                return ValidationResult(
                    passed=False, checks=["Falta evidencia independiente obligatoria de seguridad."], security=report,
                )
        if problems:
            return ValidationResult(passed=False, repairable=True, checks=problems, security=report)
        return ValidationResult(passed=True, checks=checks, security=report)

    def _matches(self, workspace: Path, case: ProbeCase, deadline: float, project_id: UUID) -> bool:
        self._check_cancelled(project_id)
        entrypoint = safe_path(workspace, case.entrypoint)
        if not entrypoint.is_file() or entrypoint.suffix != ".py":
            return False
        relative = entrypoint.relative_to(workspace).as_posix()
        command = ["python", "-E", "-s", "-B", f"./{relative}", *case.args]
        result = self.sandbox.run(workspace, command, remaining(deadline))
        self._check_cancelled(project_id)
        remaining(deadline)
        if (result.exit_code, result.stderr) != (case.exit_code, case.stderr):
            return False
        if case.stdout_json is None:
            return result.stdout == case.stdout
        try:
            observed = json.loads(result.stdout, object_pairs_hook=_unique_object)
            return json.dumps(observed, sort_keys=True, allow_nan=False) == json.dumps(
                case.stdout_json, sort_keys=True, allow_nan=False,
            )
        except (ValueError, RecursionError):
            return False


def _record_integrity(verified: bool) -> SecurityEvidence:
    return SecurityEvidence(
        control_id="artifact_integrity", applicable=True, severity="high",
        result="passed" if verified else "failed",
        evidence=("Validador técnico aprobado y huella ZIP estable." if verified else "El control de descarga falló."),
        limitation="La huella cubre los bytes exportados. El operador debe impedir escrituras concurrentes en el almacén.",
    )


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("La salida JSON contiene claves repetidas.")
    return result
