"""Local-first deployment composition for the merged M05 runtime."""

from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from os import environ
from pathlib import Path
from threading import Event, Thread

from .contracts import BuildRequest, BuildResponse, ErrorCode, ModelRequest, ModelResponse, Stage, TERMINAL_STAGES, operation_id_for
from .public_research import PublicSourceReader, SearxngSearchProvider
from .runtime.artifacts import ArtifactStore
from .runtime.builder import BuildOptions, IsolatedOpenCode, OpenCodeRunner
from .runtime.core import failure
from .runtime.models import ModelCall, ModelRouter
from .runtime.sandbox import DockerSandbox
from .runtime.validation import Validator
from .storage import SQLiteStore
from .web_runtime import RuntimeBindings


@dataclass(frozen=True)
class LocalJsonModel:
    router: ModelRouter

    def generate(self, request: ModelRequest) -> ModelResponse:
        call = ModelCall(
            **request.model_dump(), response_format="json", max_tokens=min(1024, self.router.ollama.context_tokens // 2),
            sensitivity="sensitive", external_allowed=False,
        )
        result = self.router.generate(call)
        return ModelResponse(text=result.text, provider=result.provider, model=result.model)


@dataclass(frozen=True)
class ProjectOpenCode:
    runner: OpenCodeRunner
    store: SQLiteStore
    runtime_id: str

    def build(self, request: BuildRequest) -> BuildResponse:
        project = self.store.get(request.project_id)
        settings = self.store.get_execution(request.project_id) or {}
        if project.stage == Stage.CANCELLED:
            raise failure(ErrorCode.CANCELLED, "Construcción cancelada.")
        if (
            project.stage not in (Stage.BUILDING, Stage.REPAIRING)
            or request.operation_id != operation_id_for(project.id, project.stage, project.repairs)
            or settings.get("runtime_id") != self.runtime_id
            or settings.get("authorize_external_runners") is not True
            or settings.get("public_input_confirmed") is not True
        ):
            raise failure(ErrorCode.INVALID_INPUT, "El proyecto no autorizó esta operación de OpenCode.")

        stop = Event()
        cancelled = Event()

        def watch() -> None:
            while not stop.wait(0.2):
                try:
                    if self.store.get(project.id).stage not in TERMINAL_STAGES:
                        continue
                except Exception:
                    pass
                cancelled.set()
                return

        worker = Thread(target=watch, daemon=True)
        worker.start()
        try:
            return self.runner.build(request, options=BuildOptions(public=True, external_allowed=True), cancel=cancelled)
        finally:
            stop.set()
            worker.join(timeout=0.5)


@dataclass(frozen=True)
class TrustedDeployment:
    """Hooks whose runtime isolation and price authority are validated by the operator."""

    isolated_execute: IsolatedOpenCode
    free_model_check: Callable[[str], bool]
    probes: tuple


def _required(name: str) -> str:
    value = environ.get(name, "").strip()
    if not value:
        raise ValueError(f"Falta configurar {name}.")
    return value


def _deployment() -> TrustedDeployment:
    module, separator, name = _required("TIMBA_M05_DEPLOYMENT").partition(":")
    if not module or not separator or not name.isidentifier():
        raise ValueError("Usa modulo:funcion para TIMBA_M05_DEPLOYMENT.")
    hooks = getattr(import_module(module), name)()
    if (
        not isinstance(hooks, TrustedDeployment) or not callable(hooks.isolated_execute)
        or not callable(hooks.free_model_check) or not hooks.probes
    ):
        raise ValueError("La fábrica requiere aislamiento, comprobación de precio y sondas de confianza.")
    return hooks


def create_runtime() -> RuntimeBindings:
    """Create bindings only after infrastructure and trusted policy are supplied."""
    hooks = _deployment()
    runtime_id = _required("TIMBA_M05_RUNTIME_ID")
    topics = tuple(item.strip() for item in _required("TIMBA_M05_PUBLIC_TOPICS").split(",") if item.strip())
    if not topics:
        raise ValueError("Se requiere al menos un tema público.")
    endpoint = _required("TIMBA_M05_SEARCH_ENDPOINT")
    search = SearxngSearchProvider(endpoint, allow_local=environ.get("TIMBA_M05_SEARCH_LOOPBACK") == "true")
    artifacts = ArtifactStore(Path(_required("TIMBA_M05_ARTIFACT_ROOT")))
    sandbox = DockerSandbox(artifacts.root, image=_required("TIMBA_M05_DOCKER_IMAGE"))
    status = sandbox.status()
    if not status.rootless or not status.limits_available:
        raise failure(ErrorCode.UNAVAILABLE, "La validación necesita Docker rootless con límites efectivos.")
    sandbox._check_image(status.context, 5, None)
    router = ModelRouter.from_env()
    if not router.ollama.available():
        raise failure(ErrorCode.UNAVAILABLE, "El modelo local configurado no está disponible.")
    project_store = SQLiteStore(environ.get("TIMBA_DB", "timba.sqlite3"))
    runner = OpenCodeRunner(artifacts, isolated_execute=hooks.isolated_execute, free_model_check=hooks.free_model_check)
    from .m05_artifacts import ApprovedArtifactResolver
    from .m05_criteria import CriterionTestRunner

    hosts = tuple(item.strip() for item in environ.get("TIMBA_M05_SOURCE_HOSTS", "").split(",") if item.strip())
    return RuntimeBindings(
        model=LocalJsonModel(router), search=search, build=ProjectOpenCode(runner, project_store, runtime_id),
        test=CriterionTestRunner(Validator(artifacts, sandbox), artifacts, sandbox, project_store, probes=hooks.probes),
        artifact_resolver=ApprovedArtifactResolver(project_store, artifacts),
        source_reader=PublicSourceReader(hosts) if hosts else None,
        model_is_local=True, runners_are_local=False, public_search_topics=topics, runtime_id=runtime_id,
    )
