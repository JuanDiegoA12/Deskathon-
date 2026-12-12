"""Local-first deployment composition for the merged M05 runtime."""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import InvalidOperation
from importlib import import_module
from os import environ
from pathlib import Path
from threading import Event, Thread
from uuid import UUID, uuid4

from pydantic import ValidationError

from .contracts import (
    AgentRole, BuildRequest, BuildResponse, ErrorCode, ModelRequest, ModelResponse, RuntimeFailure,
    SearchRequest, Stage, TERMINAL_STAGES, TestRunner, operation_id_for,
)
from .m05_criteria import CriterionProbe, CriterionTestRunner, PlanProvider
from .m11_observations import ObservationRegistry
from .public_research import PublicSourceReader, SearxngSearchProvider
from .runtime.artifacts import ArtifactStore
from .runtime.builder import BuildOptions, IsolatedOpenCode, OpenCodeRunner
from .runtime.core import failure
from .runtime.models import ModelCall, ModelRouter
from .runtime.sandbox import DockerSandbox
from .runtime.validation import Validator
from .scanning import ScannerRegistry
from .specialized import Blueprint, InferenceTimeouts
from .storage import SQLiteStore
from .web_runtime import RuntimeAvailabilityError, RuntimeBindings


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
    coverage_check: Callable[[Blueprint], list[str]] | None = None
    plan_check: Callable[[UUID, Blueprint], None] | None = None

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

        if self.coverage_check is not None or self.plan_check is not None:
            architect = project.results.get(AgentRole.ARCHITECT)
            if architect is None or not architect.ok or architect.role != AgentRole.ARCHITECT:
                raise failure(ErrorCode.INVALID_OUTPUT, "El proyecto no tiene un blueprint verificable.")
            try:
                blueprint = Blueprint.model_validate(architect.outputs)
                proposed = Blueprint.model_validate(request.specification.get("blueprint"))
            except ValidationError:
                raise failure(ErrorCode.INVALID_OUTPUT, "El proyecto no tiene un blueprint verificable.") from None
            if proposed != blueprint:
                raise failure(ErrorCode.INVALID_INPUT, "La construcción no corresponde al diseño registrado.")
            if self.coverage_check is not None:
                issues = self.coverage_check(blueprint)
                if issues:
                    raise failure(ErrorCode.VALIDATION_FAILED, " ".join(issues))
            if self.plan_check is not None:
                self.plan_check(project.id, blueprint)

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
    probes: tuple[CriterionProbe, ...] = ()
    plan_provider: PlanProvider | None = None
    observation_registry: ObservationRegistry | None = None
    scanner_registry: ScannerRegistry | None = None
    technical_validator: TestRunner | None = None


def _required(name: str) -> str:
    value = environ.get(name, "").strip()
    if not value:
        code = "deployment_missing" if name == "TIMBA_M05_DEPLOYMENT" else "configuration_invalid"
        raise RuntimeAvailabilityError(code)
    return value


def _deployment() -> TrustedDeployment:
    module, separator, name = _required("TIMBA_M05_DEPLOYMENT").partition(":")
    if not module or not separator or not name.isidentifier():
        raise RuntimeAvailabilityError("deployment_invalid")
    try:
        hooks = getattr(import_module(module), name)()
    except Exception:
        raise RuntimeAvailabilityError("deployment_invalid") from None
    if (
        not isinstance(hooks, TrustedDeployment) or not callable(hooks.isolated_execute)
        or not callable(hooks.free_model_check)
        or not hooks.probes and not callable(hooks.plan_provider)
        or hooks.probes and hooks.plan_provider is not None
    ):
        raise RuntimeAvailabilityError("deployment_invalid")
    return hooks


def create_runtime() -> RuntimeBindings:
    """Create bindings only after infrastructure and trusted policy are supplied."""
    hooks = _deployment()
    runtime_id = _required("TIMBA_M05_RUNTIME_ID")
    topics = tuple(item.strip() for item in _required("TIMBA_M05_PUBLIC_TOPICS").split(",") if item.strip())
    if not topics:
        raise RuntimeAvailabilityError("configuration_invalid")
    try:
        timeouts = InferenceTimeouts(
            analyst=environ.get("TIMBA_M05_ANALYST_TIMEOUT_SECONDS", "60"),
            researcher=environ.get("TIMBA_M05_RESEARCHER_TIMEOUT_SECONDS", "60"),
            architect=environ.get("TIMBA_M05_ARCHITECT_TIMEOUT_SECONDS", "180"),
        )
        artifacts = ArtifactStore(Path(_required("TIMBA_M05_ARTIFACT_ROOT")))
    except (ValueError, OSError):
        raise RuntimeAvailabilityError("configuration_invalid") from None
    try:
        sandbox = DockerSandbox(artifacts.root, image=_required("TIMBA_M05_DOCKER_IMAGE"))
    except (ValueError, RuntimeFailure):
        raise RuntimeAvailabilityError("validation_image_unavailable") from None
    try:
        status = sandbox.status()
    except (RuntimeFailure, OSError):
        raise RuntimeAvailabilityError("sandbox_unavailable") from None
    if not status.rootless or not status.limits_available:
        raise RuntimeAvailabilityError("sandbox_unavailable")
    try:
        sandbox._check_image(status.context, 5, None)
    except (RuntimeFailure, OSError):
        raise RuntimeAvailabilityError("validation_image_unavailable") from None
    try:
        router = ModelRouter.from_env()
    except (ValueError, InvalidOperation):
        raise RuntimeAvailabilityError("model_config_invalid") from None
    if not router.ollama.available():
        raise RuntimeAvailabilityError("ollama_unavailable")
    endpoint = _required("TIMBA_M05_SEARCH_ENDPOINT")
    try:
        search = SearxngSearchProvider(endpoint, allow_local=environ.get("TIMBA_M05_SEARCH_LOOPBACK") == "true")
    except (RuntimeFailure, OSError):
        raise RuntimeAvailabilityError("search_unavailable") from None
    project_store = SQLiteStore(environ.get("TIMBA_DB", "timba.sqlite3"))
    runner = OpenCodeRunner(artifacts, isolated_execute=hooks.isolated_execute, free_model_check=hooks.free_model_check)
    from .m05_artifacts import ApprovedArtifactResolver
    hosts = tuple(item.strip() for item in environ.get("TIMBA_M05_SOURCE_HOSTS", "").split(",") if item.strip())
    planned = hooks.plan_provider is not None or hooks.observation_registry is not None
    test = CriterionTestRunner(
        hooks.technical_validator if hooks.technical_validator is not None else Validator(artifacts, sandbox),
        artifacts, sandbox, project_store, probes=hooks.probes, require_security=True,
        runtime_id=runtime_id if planned else None,
        plan_provider=hooks.plan_provider, observation_registry=hooks.observation_registry,
        scanner_registry=hooks.scanner_registry,
    )
    bindings = RuntimeBindings(
        model=LocalJsonModel(router), search=search,
        build=ProjectOpenCode(
            runner, project_store, runtime_id, coverage_check=test.coverage_issues,
            plan_check=test.authorize_plan if planned else None,
        ),
        test=test,
        artifact_resolver=ApprovedArtifactResolver(project_store, artifacts),
        source_reader=PublicSourceReader(hosts) if hosts else None,
        model_is_local=True, runners_are_local=False, public_search_topics=topics, runtime_id=runtime_id,
        inference_timeouts=timeouts, acceptance_catalog=test.acceptance_catalog(),
        security_by_format=test.security_by_format(), design_coverage=test.coverage_issues,
    )
    try:
        search.search(SearchRequest(
            operation_id=uuid4(), query="SearXNG", limit=1, timeout_seconds=5,
        ))
    except (RuntimeFailure, OSError):
        raise RuntimeAvailabilityError("search_unavailable") from None
    return bindings
