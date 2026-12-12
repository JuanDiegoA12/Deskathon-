"""Operator-owned M05/M10 deployment for the ATS demonstration."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

from timba.contracts import AgentRole, BuildRequest, BuildResponse, ErrorCode, SearchRequest, Stage, operation_id_for
from timba.m05_artifacts import ApprovedArtifactResolver
from timba.m05_criteria import CriterionTestRunner
from timba.m05_runtime import LocalJsonModel, TrustedDeployment
from timba.public_research import PublicSourceReader, SearxngSearchProvider
from timba.runtime.artifacts import ArtifactStore
from timba.runtime.core import failure
from timba.runtime.local_builder import OllamaBuildRunner
from timba.runtime.models import ModelCall, ModelRouter, Ollama
from timba.runtime.opencode_docker import DockerOpenCode
from timba.runtime.sandbox import DockerSandbox
from timba.runtime.validation import Validator
from timba.runtime.zen_price import ZeroPrice
from timba.specialized import Blueprint, InferenceTimeouts
from timba.storage import SQLiteStore
from timba.web_runtime import RuntimeAvailabilityError, RuntimeBindings


def create_deployment() -> TrustedDeployment:
    from tests.acceptance.ats_probes import ats_probes

    if os.getenv("FREE_ONLY", "true") != "true" or Decimal(os.getenv("MAX_COST_USD", "0")) != 0:
        raise ValueError("El despliegue exige el presupuesto de USD 0.")
    checker = ZeroPrice()
    executor = DockerOpenCode(
        Path(os.environ["TIMBA_M05_ARTIFACT_ROOT"]),
        os.getenv("TIMBA_M05_OPENCODE_IMAGE") or os.environ["TIMBA_M05_DOCKER_IMAGE"],
        Path(os.environ["TIMBA_M05_OPENCODE_BINARY"]), os.environ["TIMBA_M05_OPENCODE_SHA256"],
    )
    executor.preflight()
    if not checker(os.getenv("OPENCODE_MODEL", "opencode/big-pickle")):
        raise ValueError("No se confirmó precio cero en el catálogo oficial.")
    return TrustedDeployment(isolated_execute=executor, free_model_check=checker, probes=ats_probes())


def create_app():
    """Load the synchronous transport and Docker preflight off Uvicorn's event loop."""
    from timba.api import create_default_app

    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(create_default_app).result()


class _StructuredOllama(Ollama):
    """Constrain the local response with the agent's existing schema."""

    def complete(self, call: ModelCall, model: str, deadline: float):
        try:
            context = json.loads(call.prompt)
            schema = context.pop("response_schema")
            if not isinstance(schema, dict) or schema.get("type") != "object":
                raise ValueError
        except (AttributeError, KeyError, TypeError, ValueError):
            raise failure(ErrorCode.INVALID_INPUT, "El agente no proporcionó un esquema JSON local válido.") from None
        prompt = json.dumps(context, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        bound = call.model_copy(update={"prompt": prompt, "json_schema": schema})
        return super().complete(bound, model, deadline)


@dataclass(frozen=True)
class _ProjectLocalBuild:
    runner: OllamaBuildRunner
    store: SQLiteStore
    runtime_id: str
    validator: CriterionTestRunner

    def build(self, request: BuildRequest) -> BuildResponse:
        project = self.store.get(request.project_id)
        settings = self.store.get_execution(project.id) or {}
        if project.stage == Stage.CANCELLED:
            raise failure(ErrorCode.CANCELLED, "Construcción cancelada.")
        if (
            project.stage not in (Stage.BUILDING, Stage.REPAIRING)
            or request.operation_id != operation_id_for(project.id, project.stage, project.repairs)
            or settings.get("runtime_id") != self.runtime_id
            or settings.get("authorize_external_runners") is not False
            or settings.get("authorize_external_model") is not False
        ):
            raise failure(ErrorCode.INVALID_INPUT, "El proyecto no autorizó esta operación local.")

        architect = project.results.get(AgentRole.ARCHITECT)
        if architect is None or not architect.ok:
            raise failure(ErrorCode.INVALID_OUTPUT, "El proyecto no tiene un blueprint verificable.")
        try:
            recorded = Blueprint.model_validate(architect.outputs)
            proposed = Blueprint.model_validate(request.specification.get("blueprint"))
        except ValidationError:
            raise failure(ErrorCode.INVALID_OUTPUT, "El proyecto no tiene un blueprint verificable.") from None
        if proposed != recorded:
            raise failure(ErrorCode.INVALID_INPUT, "La construcción no corresponde al diseño registrado.")
        issues = self.validator.coverage_issues(recorded)
        if issues:
            raise failure(ErrorCode.VALIDATION_FAILED, " ".join(issues))

        previous_role = AgentRole.REPAIRER if project.repairs > 1 else AgentRole.BUILDER
        previous = project.results.get(previous_role) if project.stage == Stage.REPAIRING else None
        if (project.stage == Stage.REPAIRING and (previous is None or not previous.ok)
                or request.previous_artifacts != (previous.artifact_refs if previous else [])):
            raise failure(ErrorCode.INVALID_INPUT, "La reparación no corresponde al candidato registrado.")
        return self.runner.build(request)


def create_local_runtime() -> RuntimeBindings:
    """Explicit, offline-inference composition using the existing ATS verification and delivery."""
    from tests.acceptance.ats_probes import ats_probes

    if os.getenv("FREE_ONLY", "true") != "true" or Decimal(os.getenv("MAX_COST_USD", "0")) != 0:
        raise RuntimeAvailabilityError("model_config_invalid")
    artifacts = ArtifactStore(Path(os.environ["TIMBA_M05_ARTIFACT_ROOT"]))
    project_store = SQLiteStore(os.environ["TIMBA_DB"])
    runtime_id = os.environ["TIMBA_M05_LOCAL_RUNTIME_ID"]
    topics = tuple(value.strip() for value in os.environ["TIMBA_M05_PUBLIC_TOPICS"].split(",") if value.strip())
    sandbox = DockerSandbox(artifacts.root, image=os.environ["TIMBA_M05_DOCKER_IMAGE"])
    status = sandbox.status()
    if not status.rootless or not status.limits_available:
        raise RuntimeAvailabilityError("sandbox_unavailable")
    sandbox._check_image(status.context, 5, None)

    base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    structured = _StructuredOllama(base_url, "qwen3:1.7b", context_tokens=8192)
    coder = Ollama(base_url, "qwen2.5-coder:3b")
    if not structured.available() or not coder.available():
        raise RuntimeAvailabilityError("ollama_unavailable")

    search = SearxngSearchProvider(os.environ["TIMBA_M05_SEARCH_ENDPOINT"],
                                   allow_local=os.getenv("TIMBA_M05_SEARCH_LOOPBACK") == "true")
    search.search(SearchRequest(operation_id=uuid4(), query="SearXNG", limit=1, timeout_seconds=10))
    hosts = tuple(host.strip() for host in os.getenv("TIMBA_M05_SOURCE_HOSTS", "").split(",") if host.strip())
    validator = CriterionTestRunner(
        Validator(artifacts, sandbox), artifacts, sandbox, project_store, probes=ats_probes(), require_security=True,
    )
    return RuntimeBindings(
        model=LocalJsonModel(ModelRouter(structured)),
        search=search,
        build=_ProjectLocalBuild(OllamaBuildRunner(artifacts, coder), project_store, runtime_id, validator),
        test=validator, artifact_resolver=ApprovedArtifactResolver(project_store, artifacts),
        source_reader=PublicSourceReader(hosts) if hosts else None,
        model_is_local=True, runners_are_local=True, public_search_topics=topics, runtime_id=runtime_id,
        inference_timeouts=InferenceTimeouts(analyst=240, researcher=180, architect=480),
        acceptance_catalog=validator.acceptance_catalog(), security_by_format=validator.security_by_format(),
        design_coverage=validator.coverage_issues,
    )
