"""Operator-supplied runtime bindings and project-scoped execution authorization."""

import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from importlib import import_module
from typing import Annotated
from uuid import UUID

from pydantic import Field, StrictBool, model_validator

from .agents import AgentSet
from .contracts import (
    BuildRequest, BuildResponse, BuildRunner, Contract, ErrorCode, Failure,
    ModelProvider, ModelRequest, ModelResponse, ProjectState, RuntimeFailure,
    SearchProvider, SecurityControlId, TestRequest, TestRunner, Timeout, ValidationResult,
)
from .environment import AuthorizedResource, AuthorizedSystem, EnvironmentExplorer, PortableId
from .public_research import PublicSourceReader
from .security import CREDENTIALS
from .specialized import (
    AcceptanceCatalog, DesignCoverage, InferenceTimeouts, PrepareDesign, PrivacyPolicy, SoftwareFormat, Topic,
    create_specialized_agents,
)

_SENSITIVE = re.compile(
    CREDENTIALS.pattern
    + r"|\b[A-Za-z0-9_.+%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
    + r"""|(?:/(?:home|users|etc)/|\b[A-Z]:\\Users\\)[^\s"']+""",
    flags=re.IGNORECASE,
)


class RuntimeAvailabilityError(ValueError):
    """A startup failure with a fixed message suitable for the local interface."""

    _MESSAGES = {
        "runtime_unconfigured": "Configura TIMBA_RUNTIME_FACTORY y reinicia Timba.",
        "runtime_load_failed": "Timba no pudo cargar la configuración del runtime. Revisa el despliegue con el operador.",
        "deployment_missing": "Configura TIMBA_M05_DEPLOYMENT con los componentes de confianza de Juan.",
        "final_probes_missing": "Configura TIMBA_FINAL_PROBES_FACTORY con el catálogo autorizado para esta demostración.",
        "deployment_invalid": "Revisa el módulo de despliegue, el ejecutor aislado, el comprobador de precio cero y las sondas.",
        "configuration_invalid": "Revisa las variables TIMBA_M05, los plazos de inferencia y el directorio de artefactos.",
        "model_config_invalid": "Revisa la configuración del adaptador local de Ollama.",
        "ollama_unavailable": "Inicia Ollama y comprueba que el modelo local configurado esté disponible.",
        "search_unavailable": "Comprueba la URL de SearXNG y que el endpoint de búsqueda responda en JSON.",
        "sandbox_unavailable": "Comprueba Docker rootless, seccomp y los límites efectivos de CPU, memoria y procesos.",
        "validation_image_unavailable": "Comprueba el ID SHA256 de la imagen local aprobada para validación.",
    }

    def __init__(self, code: str):
        self.code = code
        self.public_message = self._MESSAGES[code]
        super().__init__(self.public_message)


class ExecutionDenied(ValueError):
    """Safe, GUI-visible explanation of a rejected execution configuration."""


class ExecutionOptions(Contract):
    resource_ids: Annotated[tuple[PortableId, ...], Field(max_length=30)] = ()
    public_search_topics: Annotated[tuple[Topic, ...], Field(max_length=20)] = ()
    authorize_external_model: StrictBool = False
    authorize_external_runners: StrictBool = False
    public_input_confirmed: StrictBool = False

    @model_validator(mode="after")
    def distinct_values(self):
        if len(self.resource_ids) != len(set(self.resource_ids)):
            raise ValueError("Los identificadores de recursos deben ser distintos.")
        if len(self.public_search_topics) != len({item.casefold() for item in self.public_search_topics}):
            raise ValueError("Los temas públicos deben ser distintos.")
        return self

    def canonical(self) -> dict:
        settings = self.model_dump(mode="json")
        settings["resource_ids"] = sorted(settings["resource_ids"])
        settings["public_search_topics"] = sorted(settings["public_search_topics"])
        return settings


@dataclass(frozen=True)
class ArtifactDownload:
    filename: str
    content: bytes


ArtifactResolver = Callable[[UUID, str], ArtifactDownload | None]


@dataclass(frozen=True)
class RuntimeBindings:
    """Ports supplied by the trusted operator or the runtime maintained by Juan."""

    model: ModelProvider
    search: SearchProvider
    build: BuildRunner
    test: TestRunner
    model_is_local: bool
    runners_are_local: bool
    public_search_topics: tuple[str, ...]
    runtime_id: str
    resources: tuple[AuthorizedResource, ...] = ()
    systems: tuple[AuthorizedSystem, ...] = ()
    source_reader: PublicSourceReader | None = None
    artifact_resolver: ArtifactResolver | None = None
    inference_timeouts: InferenceTimeouts = field(default_factory=InferenceTimeouts)
    acceptance_catalog: AcceptanceCatalog = field(default_factory=dict)
    security_by_format: Mapping[SoftwareFormat, tuple[SecurityControlId, ...]] = field(default_factory=dict)
    design_coverage: DesignCoverage | None = None
    build_timeout_seconds: Timeout = 600
    prepare_design: PrepareDesign | None = None

    def __post_init__(self):
        ports = ((self.model, "generate"), (self.search, "search"), (self.build, "build"), (self.test, "test"))
        if any(not callable(getattr(provider, method, None)) for provider, method in ports):
            raise TypeError("La configuración debe suministrar los cuatro puertos.")
        if not isinstance(self.model_is_local, bool) or not isinstance(self.runners_are_local, bool):
            raise TypeError("Declara explícitamente si los puertos operan en local.")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", self.runtime_id):
            raise ValueError("El runtime requiere un identificador portable.")
        if self.artifact_resolver is not None and not callable(self.artifact_resolver):
            raise TypeError("El resolutor de artefactos debe ser invocable.")
        if len({resource.id for resource in self.resources}) != len(self.resources):
            raise ValueError("Los recursos autorizados deben tener identificadores únicos.")
        policy = PrivacyPolicy(public_search_topics=self.public_search_topics)
        if any(_SENSITIVE.search(topic) for topic in policy.public_search_topics):
            raise ValueError("El catálogo de búsqueda incluye datos no públicos.")
        if len(set(policy.public_search_topics)) != len(policy.public_search_topics):
            raise ValueError("El catálogo no admite temas duplicados.")
        object.__setattr__(self, "public_search_topics", policy.public_search_topics)

    def allowed_resources(self, project_id: UUID | None = None) -> tuple[AuthorizedResource, ...]:
        return tuple(resource for resource in self.resources if resource.project_id in (None, project_id))

    def agents_for(self, project: ProjectState, options: ExecutionOptions) -> AgentSet:
        resources = {resource.id: resource for resource in self.allowed_resources(project.id)}
        if not set(options.resource_ids) <= resources.keys():
            raise ExecutionDenied("La selección incluye recursos que no están autorizados para este proyecto.")
        if not options.public_search_topics or not set(options.public_search_topics) <= set(self.public_search_topics):
            raise ExecutionDenied("Selecciona al menos un tema público autorizado del catálogo.")
        if options.authorize_external_model == self.model_is_local:
            raise ExecutionDenied("La autorización del modelo no coincide con el destino configurado.")
        if options.authorize_external_runners == self.runners_are_local:
            raise ExecutionDenied("La autorización del ejecutor no coincide con el destino configurado.")

        external = not self.model_is_local or not self.runners_are_local
        if external:
            if not options.public_input_confirmed:
                raise ExecutionDenied("Confirma que los insumos de este proyecto son públicos.")
            if options.resource_ids or _SENSITIVE.search(project.brief):
                raise ExecutionDenied("Un proyecto con recursos privados o señales de credenciales no puede usar puertos externos.")

        policy = PrivacyPolicy(
            model_is_local=self.model_is_local,
            public_input_confirmed=options.public_input_confirmed,
            runners_are_local=self.runners_are_local,
            public_search_topics=tuple(sorted(options.public_search_topics)),
            external_model_projects=() if self.model_is_local else (project.id,),
            external_runner_projects=() if self.runners_are_local else (project.id,),
        )
        environment = EnvironmentExplorer(
            resources=(resources[ident] for ident in options.resource_ids),
            systems=() if external else self.systems,
        )
        return create_specialized_agents(
            model=self.model if self.model_is_local else _PublicModel(self.model),
            search=self.search,
            build=self.build if self.runners_are_local else _PublicBuild(self.build),
            test=self.test if self.runners_are_local else _PublicTest(self.test),
            privacy=policy, environment=environment, source_reader=self.source_reader,
            inference_timeouts=self.inference_timeouts, acceptance_catalog=self.acceptance_catalog,
            require_security=True, security_by_format=self.security_by_format, design_coverage=self.design_coverage,
            build_timeout_seconds=self.build_timeout_seconds,
            prepare_design=self.prepare_design,
        )


def _public_payload(value: str) -> None:
    if _SENSITIVE.search(value):
        raise RuntimeFailure(Failure(
            code=ErrorCode.INVALID_INPUT, message="Se bloqueó una salida externa con posibles datos sensibles.",
        ))


@dataclass(frozen=True)
class _PublicModel:
    provider: ModelProvider

    def generate(self, request: ModelRequest) -> ModelResponse:
        _public_payload(request.prompt)
        return self.provider.generate(request)


@dataclass(frozen=True)
class _PublicBuild:
    runner: BuildRunner

    def build(self, request: BuildRequest) -> BuildResponse:
        _public_payload(json.dumps(request.specification, ensure_ascii=False))
        for ref in request.previous_artifacts:
            _public_payload(ref)
        return self.runner.build(request)


@dataclass(frozen=True)
class _PublicTest:
    runner: TestRunner

    def test(self, request: TestRequest) -> ValidationResult:
        for ref in request.artifact_refs:
            _public_payload(ref)
        return self.runner.test(request)


def load_runtime(reference: str) -> RuntimeBindings:
    module_name, separator, name = reference.partition(":")
    if not module_name or not separator or not name.isidentifier():
        raise ValueError("Usa un factory local de confianza con el formato modulo:funcion.")
    bindings = getattr(import_module(module_name), name)()
    if not isinstance(bindings, RuntimeBindings):
        raise TypeError("El factory debe devolver RuntimeBindings.")
    return bindings
