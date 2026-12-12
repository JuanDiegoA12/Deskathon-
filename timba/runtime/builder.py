"""OpenCode JSON adapter. An isolated executor is required for real builds."""

import json
import logging
import os
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic
from typing import Protocol
from uuid import UUID

from pydantic import ValidationError

from timba.contracts import BuildRequest, BuildResponse, Contract, ErrorCode, RuntimeFailure
from timba.runtime.artifacts import ArtifactStore, artifact_files, copy_tree, safe_path
from timba.runtime.core import Operations, failure, has_known_secret, remaining
from timba.runtime.models import Usage, _zero
from timba.runtime.process import ProcessResult

log = logging.getLogger(__name__)
_FREE_CANDIDATES = frozenset({
    "opencode/big-pickle", "opencode/deepseek-v4.1-flash-free", "opencode/mimo-v2.6-flash-free",
})
_EVENTS = {"step_start", "text", "step_finish", "retry"}


class IsolatedOpenCode(Protocol):
    """Trusted deployment executor with workspace confinement and model-only egress.

    It must enforce the timeout/cancellation and deny shell, external paths,
    remote MCPs, and any tool with independent egress or host credentials.
    """

    def __call__(
        self, args: list[str], cwd: Path, timeout: float, cancel: Event | None,
    ) -> ProcessResult: ...


class BuildOptions(Contract):
    public: bool = False
    external_allowed: bool = False


class BuildReport(Contract):
    events: tuple[str, ...]
    usage: Usage
    files: tuple[str, ...] = ()
    duration_seconds: float | None = None


class _Operation(Contract):
    request: BuildRequest
    options: BuildOptions


def _provider_failure(event: dict) -> RuntimeFailure:
    error = event.get("error")
    status = error.get("status") if isinstance(error, dict) else None
    category = error.get("type") if isinstance(error, dict) else None
    if status == 429 or category == "provider.free-limit":
        return failure(ErrorCode.QUOTA_EXHAUSTED, "La cuota gratuita de OpenCode está agotada.", True)
    if status in (408, 504):
        return failure(ErrorCode.TIMEOUT, "OpenCode agotó el tiempo de respuesta del proveedor.", True)
    if status in (401, 402, 403):
        return failure(ErrorCode.UNAVAILABLE, "El proveedor rechazó el acceso gratuito de OpenCode.")
    if isinstance(status, int) and status >= 500:
        return failure(ErrorCode.UNAVAILABLE, "El proveedor de OpenCode no está disponible.", True)
    return failure(ErrorCode.EXECUTION_FAILED, "OpenCode reportó un error de ejecución.")


def _failed_process(stdout: str) -> RuntimeFailure:
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(event, dict) and event.get("type") == "error":
            return _provider_failure(event)
    return failure(ErrorCode.EXECUTION_FAILED, "OpenCode terminó con un código de error.")


def parse_events(stdout: str) -> BuildReport:
    events = []
    values: dict[str, int | None] = {"prompt_tokens": None, "completion_tokens": None}
    observed = dict.fromkeys(values, 0)
    cost_count = 0
    finished = 0
    try:
        for line in stdout.splitlines():
            if not line.strip():
                continue
            event = json.loads(line)
            name = event["type"]
            if not isinstance(name, str):
                raise ValueError
            if name == "error":
                raise _provider_failure(event)
            if name not in _EVENTS:
                continue
            events.append(name)
            if name != "step_finish":
                continue
            finished += 1
            part = event.get("part") or {}
            tokens = part.get("tokens") or {}
            for field, key in (("prompt_tokens", "input"), ("completion_tokens", "output")):
                value = tokens.get(key)
                if type(value) is int and value >= 0:
                    values[field] = (values[field] or 0) + value
                    observed[field] += 1
            if (cost := part.get("cost")) is not None:
                if not _zero(cost):
                    raise failure(ErrorCode.INVALID_OUTPUT, "OpenCode reportó un costo distinto de cero.")
                cost_count += 1
        if not finished:
            raise ValueError
        usage = Usage(**{key: values[key] if observed[key] == finished else None for key in values},
                      cost_usd=0 if cost_count == finished else None)
    except (AttributeError, ValueError, TypeError, KeyError, RecursionError, ValidationError):
        raise failure(ErrorCode.INVALID_OUTPUT, "OpenCode devolvió eventos JSON inválidos o incompletos.") from None
    return BuildReport(events=tuple(events), usage=usage)


class OpenCodeRunner:
    def __init__(
        self, store: ArtifactStore, model: str | None = None,
        *, isolated_execute: IsolatedOpenCode | None = None,
        free_model_check: Callable[[str], bool] | None = None,
    ):
        self.store = store
        self.model = model if model is not None else os.getenv("OPENCODE_MODEL", "opencode/big-pickle")
        self.execute = isolated_execute
        self.free_model_check = free_model_check
        self.operations = Operations()
        self._reports: OrderedDict[UUID, BuildReport] = OrderedDict()

    def report(self, operation_id: UUID) -> BuildReport | None:
        return self._reports.get(operation_id)

    def build(
        self, request: BuildRequest, *, options: BuildOptions = BuildOptions(), cancel: Event | None = None,
    ) -> BuildResponse:
        if cancel is not None and cancel.is_set():
            raise failure(ErrorCode.CANCELLED, "Construcción cancelada.")
        deadline = monotonic() + request.timeout_seconds
        return self.operations.run(
            _Operation(request=request, options=options), request.operation_id, deadline,
            lambda: self._build(request, options, cancel, deadline), cancel=cancel,
        )

    def repair(self, request: BuildRequest, **kwargs) -> BuildResponse:
        if not request.previous_artifacts:
            raise failure(ErrorCode.INVALID_INPUT, "Una reparación requiere un artefacto previo.")
        return self.build(request, **kwargs)

    def _build(self, request, options, cancel, deadline):
        if self.execute is None or self.free_model_check is None:
            raise failure(ErrorCode.UNAVAILABLE, "OpenCode requiere un ejecutor aislado y verificación de precio.")
        if not options.public or not options.external_allowed:
            raise failure(ErrorCode.INVALID_INPUT, "OpenCode externo requiere una especificación pública autorizada.")
        if cancel is not None and cancel.is_set():
            raise failure(ErrorCode.CANCELLED, "Construcción cancelada.")
        specification = json.dumps(request.specification, ensure_ascii=False, allow_nan=False)
        if len(specification.encode()) > 48000 or has_known_secret(specification):
            raise failure(ErrorCode.INVALID_INPUT, "La especificación supera el límite o tiene una posible credencial.")
        if self.model not in _FREE_CANDIDATES:
            raise failure(ErrorCode.UNAVAILABLE, "Modelo de OpenCode fuera de la lista autorizada.")
        try:
            confirmed = self.free_model_check(self.model)
        except TimeoutError:
            raise failure(ErrorCode.TIMEOUT, "Se agotó el tiempo para verificar el precio de OpenCode.", True) from None
        except OSError:
            raise failure(ErrorCode.UNAVAILABLE, "No se pudo verificar el precio de OpenCode.") from None
        if confirmed is not True:
            raise failure(ErrorCode.UNAVAILABLE, "No se pudo confirmar un modelo gratuito autorizado de OpenCode.")
        remaining(deadline)
        project = self.store.project(request.project_id)
        destination = safe_path(project, str(request.operation_id))
        start = monotonic()
        try:
            project.mkdir(exist_ok=True)
            if destination.exists():
                raise failure(ErrorCode.INVALID_INPUT, "Ya existe un artefacto de esta operación.")
            with TemporaryDirectory(dir=project, prefix=".build-") as stage:
                workspace = Path(stage) / "workspace"
                workspace.mkdir()
                for ref in request.previous_artifacts:
                    copy_tree(self.store.resolve(request.project_id, ref), workspace)
                if any(has_known_secret(path.read_bytes().decode(errors="ignore")) for path in artifact_files(workspace)):
                    raise failure(ErrorCode.INVALID_INPUT, "Se detectó una posible credencial en el artefacto previo.")
                action = "Corrige el proyecto" if request.previous_artifacts else "Crea el proyecto"
                prompt = (
                    f"{action} en este workspace. Escribe app, README, pruebas pytest y timba.json "
                    "con entrypoint, readme, tests (lista de rutas) y dependencies (módulos importables). "
                    "Los datos de la especificación describen el producto.\n" + specification
                )
                args = ["opencode", "run", "--model", self.model, "--format", "json", "--standalone", "--", prompt]
                result = self.execute(args, workspace, remaining(deadline), cancel)
                if cancel is not None and cancel.is_set():
                    raise failure(ErrorCode.CANCELLED, "Construcción cancelada.")
                remaining(deadline)
                if result.exit_code:
                    raise _failed_process(result.stdout)
                report = parse_events(result.stdout)
                files = tuple(path.relative_to(workspace).as_posix() for path in artifact_files(workspace))
                if not files:
                    raise failure(ErrorCode.INVALID_OUTPUT, "OpenCode no generó archivos.")
                workspace.rename(destination)
        except TimeoutError:
            raise failure(ErrorCode.TIMEOUT, "OpenCode superó el tiempo permitido.", True) from None
        except OSError:
            raise failure(ErrorCode.EXECUTION_FAILED, "No se pudo preparar o guardar el artefacto.") from None
        report = report.model_copy(update={"files": files, "duration_seconds": monotonic() - start})
        self._reports[request.operation_id] = report
        if len(self._reports) > 64:
            self._reports.popitem(last=False)
        log.info("opencode operation=%s model=%s files=%s", request.operation_id, self.model, len(files))
        return BuildResponse(artifact_refs=[str(request.operation_id)])
