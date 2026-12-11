"""Concrete business agents composed from authorized runtime ports."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Literal, TypeVar
from urllib.parse import urlsplit
from uuid import UUID, uuid5

from pydantic import AwareDatetime, Field, StrictBool, StringConstraints, ValidationError, model_validator

from . import prompts
from .agents import AgentSet, CancellationCheck
from .contracts import (
    AgentResult, AgentRole, AgentTask, BuildRequest, BuildResponse, BuildRunner,
    Contract, ErrorCode, Failure, JsonData, ModelProvider, ModelRequest, ModelResponse,
    RuntimeFailure, SearchProvider, SearchRequest, SearchResponse, SecurityControlId, Stage,
    TestRequest, TestRunner, Text, Timeout, ValidationResult,
)

from .environment import EnvironmentExplorer
from .public_research import PublicSourceReader
from .security import CREDENTIALS, SecurityProfile, profile_for, security_approved

MAX_MODEL_BYTES = 32_768
T = TypeVar("T", bound=Contract)
Topic = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class InferenceTimeouts(Contract):
    analyst: Timeout = 60
    researcher: Timeout = 60
    architect: Timeout = 60


class PrivacyPolicy(Contract):
    model_is_local: bool = False
    external_model_projects: frozenset[UUID] = frozenset()
    runners_are_local: bool = False
    external_runner_projects: frozenset[UUID] = frozenset()
    public_search_topics: Annotated[tuple[Topic, ...], Field(max_length=20)] = ()
    public_input_confirmed: StrictBool = False


class Analysis(Contract):
    summary: Text
    requirements: Annotated[list[Text], Field(max_length=30)]
    constraints: Annotated[list[Text], Field(max_length=30)] = Field(default_factory=list)
    missing_indispensable: Annotated[list[Text], Field(max_length=10)] = Field(default_factory=list)
    assumptions: Annotated[list[Text], Field(max_length=20)] = Field(default_factory=list)
    financial_data: StrictBool = False
    csv_export: StrictBool = False

    @model_validator(mode="after")
    def actionable_requirements(self):
        if not (self.requirements or self.missing_indispensable):
            raise ValueError("An analysis needs requirements or indispensable missing facts")
        return self


class ResearchCategory(StrEnum):
    COMMERCIAL = "commercial"
    OPEN_SOURCE = "open_source"
    DOCUMENTATION = "documentation"
    REGULATION = "regulation"


CATEGORY_SUFFIX = {
    ResearchCategory.COMMERCIAL: "software solución comercial",
    ResearchCategory.OPEN_SOURCE: "software código abierto repositorio licencia",
    ResearchCategory.DOCUMENTATION: "documentación oficial técnica",
    ResearchCategory.REGULATION: "normativa autoridad oficial",
}


class ResearchQuery(Contract):
    category: ResearchCategory
    topics: Annotated[list[Topic], Field(min_length=1, max_length=4)]


class QueryPlan(Contract):
    queries: Annotated[list[ResearchQuery], Field(min_length=1, max_length=6)]


class EvidenceOrigin(StrEnum):
    SEARCH_HIT = "search_hit"
    SOURCE_READ = "source_read"


class SourceRecord(Contract):
    title: Text
    url: Text
    category: ResearchCategory
    observed_at: AwareDatetime
    verification: EvidenceOrigin
    evidence: str = ""
    license: Text | None = None
    read_error: ErrorCode | None = None


class ResearchReport(Contract):
    status: Literal["results", "no_results", "not_available"]
    categories_queried: list[ResearchCategory] = Field(default_factory=list)
    sources: Annotated[list[SourceRecord], Field(max_length=30)] = Field(default_factory=list)
    assumptions: list[Text] = Field(default_factory=list)


class SoftwareFormat(StrEnum):
    WEB_APP = "web_app"
    EXTENSION = "extension"
    ERP_MODULE = "erp_module"
    SCRIPT = "script"
    CLI = "cli"
    INTEGRATION = "integration"


class Approach(StrEnum):
    REUSE = "reuse"
    ADAPT = "adapt"
    INTEGRATE = "integrate"
    BUILD = "build"


CriterionId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")]


class AcceptanceCriterion(Contract):
    id: CriterionId
    description: Text
    verification: Text


AcceptanceCatalog = Mapping[SoftwareFormat, tuple[AcceptanceCriterion, ...]]


class BlueprintDraft(Contract):
    format: SoftwareFormat
    approach: Approach
    summary: Text
    target_system: Text | None = None
    evidence_refs: Annotated[list[Annotated[int, Field(ge=1)]], Field(max_length=30)] = Field(default_factory=list)
    deliverables: Annotated[list[Text], Field(min_length=1, max_length=30)]
    acceptance_criteria: Annotated[list[AcceptanceCriterion], Field(min_length=1, max_length=30)]

    @model_validator(mode="after")
    def complete_blueprint(self):
        ids = [item.id.casefold() for item in self.acceptance_criteria]
        if len(ids) != len(set(ids)):
            raise ValueError("Acceptance criteria must have distinct identifiers")
        if self.format in {SoftwareFormat.ERP_MODULE, SoftwareFormat.INTEGRATION} and not self.target_system:
            raise ValueError("ERP modules and integrations require an authorized target system")
        return self


class Blueprint(BlueprintDraft):
    security_profile: SecurityProfile | None = None


def _fail(code: ErrorCode, message: str) -> RuntimeFailure:
    return RuntimeFailure(Failure(code=code, message=message))


def _check_cancelled(is_cancelled: CancellationCheck) -> None:
    if is_cancelled():
        raise _fail(ErrorCode.CANCELLED, "Proyecto cancelado.")


def _require_runtime_access(privacy: PrivacyPolicy, project_id: UUID) -> None:
    if not (privacy.runners_are_local or project_id in privacy.external_runner_projects):
        raise _fail(ErrorCode.UNAVAILABLE, "No hay autorización para enviar datos al runtime configurado.")


def _port_output(schema: type[T], value: object) -> T:
    try:
        payload = value.model_dump() if isinstance(value, Contract) else value
        return schema.model_validate(payload)
    except ValidationError as exc:
        raise _fail(ErrorCode.INVALID_OUTPUT, "El puerto devolvió un resultado inválido.") from exc


def _structured(
    model: ModelProvider,
    privacy: PrivacyPolicy,
    task: AgentTask,
    instruction: str,
    data: JsonData,
    schema: type[T],
    is_cancelled: CancellationCheck,
    *,
    timeout_seconds: Timeout,
) -> T:
    _check_cancelled(is_cancelled)
    if not (privacy.model_is_local or task.project_id in privacy.external_model_projects):
        raise _fail(ErrorCode.UNAVAILABLE, "No hay autorización para enviar datos a este proveedor de modelos.")
    prompt = json.dumps(
        {"instruction": instruction, "input": data, "response_schema": schema.model_json_schema()},
        ensure_ascii=False, separators=(",", ":"),
    )
    if len(prompt.encode("utf-8")) > MAX_MODEL_BYTES:
        raise _fail(ErrorCode.INVALID_INPUT, "La entrada para el modelo supera el límite permitido.")
    if CREDENTIALS.search(prompt):
        raise _fail(ErrorCode.INVALID_INPUT, "La entrada para el modelo contiene posibles credenciales.")
    request = ModelRequest(
        operation_id=uuid5(task.operation_id, "structured-output"), prompt=prompt,
        timeout_seconds=timeout_seconds,
    )
    response = _port_output(ModelResponse, model.generate(request))
    _check_cancelled(is_cancelled)
    if len(response.text.encode("utf-8")) > MAX_MODEL_BYTES:
        raise _fail(ErrorCode.INVALID_OUTPUT, "La respuesta del modelo supera el límite permitido.")
    try:
        parsed = schema.model_validate_json(response.text)
    except ValidationError as exc:
        raise _fail(ErrorCode.INVALID_OUTPUT, "El modelo no devolvió el JSON estructurado esperado.") from exc
    if CREDENTIALS.search(json.dumps(parsed.model_dump(mode="json"), ensure_ascii=False)):
        raise _fail(ErrorCode.INVALID_OUTPUT, "La respuesta del modelo contiene posibles credenciales.")
    return parsed


def _prior(task: AgentTask, role: AgentRole) -> JsonData:
    previous = task.inputs.get("results", {})
    return previous.get(role.value, {}).get("outputs", {})


def _result(task: AgentTask, **fields) -> AgentResult:
    return AgentResult(operation_id=task.operation_id, role=task.role, ok=True, **fields)


class Analyst:
    role = AgentRole.ANALYST

    def __init__(self, model: ModelProvider, privacy: PrivacyPolicy, *, timeout_seconds: Timeout = 60):
        self.model = model
        self.privacy = privacy
        self.timeout_seconds = timeout_seconds

    def run(self, task: AgentTask, *, is_cancelled: CancellationCheck) -> AgentResult:
        analysis = _structured(
            self.model, self.privacy, task, prompts.ANALYST, {"brief": task.brief}, Analysis, is_cancelled,
            timeout_seconds=self.timeout_seconds,
        )
        return _result(task, outputs=analysis.model_dump(mode="json"))


def _source_url(value: str) -> str | None:
    try:
        url = urlsplit(value)
        if url.scheme != "https" or not url.hostname or url.username or url.password or url.port not in (None, 443):
            return None
        if any(character.isspace() or ord(character) < 32 for character in value) or "\\" in value:
            return None
        return url._replace(fragment="").geturl()
    except ValueError:
        return None


class Researcher:
    role = AgentRole.RESEARCHER

    def __init__(
        self, model: ModelProvider, search: SearchProvider, privacy: PrivacyPolicy,
        source_reader: PublicSourceReader | None, *, timeout_seconds: Timeout = 60,
    ):
        self.model = model
        self.search = search
        self.privacy = privacy
        self.timeout_seconds = timeout_seconds
        self.source_reader = source_reader

    def _queries(self, task: AgentTask, is_cancelled: CancellationCheck) -> list[tuple[ResearchCategory, str]]:
        _check_cancelled(is_cancelled)
        approved = {topic.casefold(): topic for topic in self.privacy.public_search_topics}
        if not approved:
            raise _fail(ErrorCode.UNAVAILABLE, "No hay temas públicos autorizados para la búsqueda.")
        plan = _structured(
            self.model, self.privacy, task, prompts.RESEARCHER,
            {"public_topics": list(approved.values())}, QueryPlan, is_cancelled,
            timeout_seconds=self.timeout_seconds,
        )
        queries = []
        for item in plan.queries:
            if any(topic.casefold() not in approved for topic in item.topics):
                raise _fail(ErrorCode.INVALID_OUTPUT, "El plan de búsqueda incluye temas no autorizados.")
            terms = [approved[topic.casefold()] for topic in item.topics]
            queries.append((item.category, " ".join([*dict.fromkeys(terms), CATEGORY_SUFFIX[item.category]])))
        return list(dict.fromkeys(queries))

    def run(self, task: AgentTask, *, is_cancelled: CancellationCheck) -> AgentResult:
        hits: dict[str, SourceRecord] = {}
        categories: set[ResearchCategory] = set()
        for category, query in self._queries(task, is_cancelled):
            _check_cancelled(is_cancelled)
            categories.add(category)
            request = SearchRequest(
                operation_id=uuid5(task.operation_id, f"query:{category}:{query}"), query=query, limit=5,
            )
            found = _port_output(SearchResponse, self.search.search(request))
            _check_cancelled(is_cancelled)
            for hit in found.hits[:request.limit]:
                url = _source_url(hit.url)
                if url and url not in hits:
                    hits[url] = SourceRecord(
                        title=hit.title[:300], url=url, category=category, observed_at=datetime.now(UTC),
                        verification=EvidenceOrigin.SEARCH_HIT, evidence=hit.excerpt[:1000],
                    )
        if self.source_reader is not None:
            for url in list(hits)[:3]:
                _check_cancelled(is_cancelled)
                record = hits[url].model_dump()
                try:
                    evidence = self.source_reader.read(url)
                except RuntimeFailure as exc:
                    record["read_error"] = exc.failure.code
                else:
                    record.update(
                        url=evidence.url, evidence=evidence.evidence[:2000], observed_at=evidence.retrieved_at,
                        verification=EvidenceOrigin.SOURCE_READ, license=evidence.license,
                    )
                hits[url] = SourceRecord.model_validate(record)
        _check_cancelled(is_cancelled)
        report = ResearchReport(
            status="results" if hits else "no_results",
            categories_queried=sorted(categories),
            sources=list(hits.values()),
            assumptions=_prior(task, AgentRole.ANALYST).get("assumptions", []),
        )
        return _result(task, outputs=report.model_dump(mode="json"))


# Closed vocabularies retain useful mentions without relaying source-controlled text.
_TECHNICAL_SIGNALS = (
    "csv.DictReader", "csv.DictWriter", "decimal.Decimal", "ElementTree",
    "XSD", "sqlite3", "FastAPI", "OpenAPI", "argparse",
    "manifest_version", "content_scripts", "browser.storage",
    "__manifest__.py", "odoo.models", "Odoo", "ERPNext", "pandas", "LibreOffice",
)
_CAPABILITY_MENTIONS = (
    "conciliación bancaria", "importación CSV", "exportación CSV", "detección de duplicados",
    "validación XML", "trazabilidad", "bank reconciliation", "duplicate detection",
    "CSV import", "CSV export",
)
_STANDARD_MENTIONS = (
    "ATS", "Anexo Transaccional Simplificado", "NIIF para las PYMES", "NIIF",
    "NIA 500", "COSO", "CFDI",
)
_LICENSE_URLS = {
    **{
        ("spdx.org", f"/licenses/{identifier}.html"): identifier
        for identifier in ("MIT", "Apache-2.0", "BSD-3-Clause", "GPL-3.0-only", "AGPL-3.0-only")
    },
    ("opensource.org", "/license/mit"): "MIT",
    ("www.apache.org", "/licenses/LICENSE-2.0"): "Apache-2.0",
    ("creativecommons.org", "/licenses/by/4.0"): "CC-BY-4.0",
}
_MENTION_PATTERNS = {
    term: re.compile(rf"(?<![\w.]){re.escape(term)}(?!\w|\.\w)", re.IGNORECASE)
    for term in (*_TECHNICAL_SIGNALS, *_CAPABILITY_MENTIONS, *_STANDARD_MENTIONS)
}


def _mentions(text: str, terms: tuple[str, ...]) -> list[str]:
    return [term for term in terms if _MENTION_PATTERNS[term].search(text)]


def _declared_license(url: str | None) -> str | None:
    if not url:
        return None
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    if parsed.scheme != "https" or parsed.query or parsed.fragment:
        return None
    return _LICENSE_URLS.get((parsed.netloc.lower(), parsed.path.rstrip("/")))


class Architect:
    role = AgentRole.ARCHITECT

    def __init__(
        self, model: ModelProvider, privacy: PrivacyPolicy, environment: EnvironmentExplorer | None,
        *, timeout_seconds: Timeout = 60, acceptance_catalog: AcceptanceCatalog | None = None,
        require_security: bool = False,
        security_by_format: Mapping[SoftwareFormat, tuple[SecurityControlId, ...]] | None = None,
    ):
        self.model = model
        self.privacy = privacy
        self.timeout_seconds = timeout_seconds
        self.environment = environment
        self.acceptance_catalog = acceptance_catalog or {}
        self.require_security = require_security
        self.security_by_format = security_by_format or {}

    def run(self, task: AgentTask, *, is_cancelled: CancellationCheck) -> AgentResult:
        _check_cancelled(is_cancelled)
        environment = (
            self.environment.discover(project_id=task.project_id).model_dump(mode="json")
            if self.environment is not None else {"resources": [], "systems": []}
        )
        analysis = _prior(task, AgentRole.ANALYST)
        try:
            research = ResearchReport.model_validate(_prior(task, AgentRole.RESEARCHER))
        except ValidationError:
            if analysis:
                raise _fail(ErrorCode.INVALID_OUTPUT, "El informe de investigación no tiene el formato esperado.") from None
            research = ResearchReport(status="not_available")
        # Externally sourced titles, excerpts and page text never become model input.
        summary = {
            "status": research.status,
            "categories_queried": research.categories_queried,
            "sources": [
                {"ref": index, "category": item.category, "verification": item.verification,
                 "declared_license": _declared_license(item.license),
                 "technical_signals": _mentions(item.evidence, _TECHNICAL_SIGNALS),
                 "capability_mentions": _mentions(item.evidence, _CAPABILITY_MENTIONS),
                 "standard_mentions": _mentions(item.evidence, _STANDARD_MENTIONS)}
                for index, item in enumerate(research.sources, start=1)
            ],
        }
        context = {"analysis": analysis or {"legacy_brief": task.brief},
                   "research_summary": summary, "environment": environment}
        if self.acceptance_catalog:
            context["authorized_acceptance"] = {
                format: [criterion.model_dump(mode="json") for criterion in criteria]
                for format, criteria in self.acceptance_catalog.items()
            }
        blueprint = _structured(
            self.model, self.privacy, task, prompts.ARCHITECT,
            context,
            BlueprintDraft, is_cancelled,
            timeout_seconds=self.timeout_seconds,
        )
        if any(ref > len(summary["sources"]) for ref in blueprint.evidence_refs):
            raise _fail(ErrorCode.INVALID_OUTPUT, "El blueprint citó una referencia de investigación inexistente.")
        if blueprint.target_system and blueprint.target_system not in {system["id"] for system in environment["systems"]}:
            raise _fail(ErrorCode.INVALID_OUTPUT, "El blueprint eligió un sistema no autorizado.")
        # The operator owns the meaning of an authorized ID. Model text cannot relabel a test.
        authorized = {item.id.casefold(): item for item in self.acceptance_catalog.get(blueprint.format, ())}
        chosen = [authorized.get(item.id.casefold(), item) for item in blueprint.acceptance_criteria]
        profile = None
        if self.require_security:
            required = list(self.security_by_format.get(blueprint.format, ()))
            if analysis.get("financial_data") is True:
                required.append("financial_integrity")
            if analysis.get("csv_export") is True:
                required.append("csv_formula")
            profile = profile_for(
                blueprint.format, public=self.privacy.public_input_confirmed,
                target_system=blueprint.target_system, resources=len(environment["resources"]),
                extra=tuple(required),
            )
        outputs = blueprint.model_copy(update={"acceptance_criteria": chosen}).model_dump(mode="json")
        if profile is not None:
            outputs["security_profile"] = profile.model_dump(mode="json")
        return _result(task, outputs=outputs)


class Developer:
    role = AgentRole.BUILDER

    def __init__(self, runner: BuildRunner, privacy: PrivacyPolicy):
        self.runner = runner
        self.privacy = privacy

    def run(self, task: AgentTask, *, is_cancelled: CancellationCheck) -> AgentResult:
        _check_cancelled(is_cancelled)
        _require_runtime_access(self.privacy, task.project_id)
        blueprint = Blueprint.model_validate(_prior(task, AgentRole.ARCHITECT))
        specification: JsonData = {
            "blueprint": blueprint.model_dump(
                mode="json", exclude={"security_profile"} if blueprint.security_profile is None else None,
            ),
            "instructions": prompts.DEVELOPER,
            "verification_instructions": prompts.VERIFIER,
        }
        candidates = []
        if task.stage == Stage.REPAIRING:
            validation = ValidationResult.model_validate(task.inputs["results"]["validator"]["validation"])
            specification["repair"] = {"attempt": task.attempt, "checks": validation.checks}
            candidates = task.inputs["artifact_refs"]
        if CREDENTIALS.search(json.dumps([specification, candidates], ensure_ascii=False)):
            raise _fail(ErrorCode.INVALID_INPUT, "La solicitud de construcción contiene posibles credenciales.")
        request = BuildRequest(
            operation_id=task.operation_id, project_id=task.project_id,
            specification=specification, previous_artifacts=candidates,
        )
        built = _port_output(BuildResponse, self.runner.build(request))
        _check_cancelled(is_cancelled)
        return _result(task, artifact_refs=built.artifact_refs)


class _DeveloperRepair:
    role = AgentRole.REPAIRER

    def __init__(self, developer: Developer):
        self.developer = developer

    def run(self, task: AgentTask, *, is_cancelled: CancellationCheck) -> AgentResult:
        return self.developer.run(task, is_cancelled=is_cancelled)


class Verifier:
    role = AgentRole.VALIDATOR

    def __init__(self, runner: TestRunner, privacy: PrivacyPolicy, *, require_security: bool = False):
        self.runner = runner
        self.privacy = privacy
        self.require_security = require_security

    def run(self, task: AgentTask, *, is_cancelled: CancellationCheck) -> AgentResult:
        _check_cancelled(is_cancelled)
        _require_runtime_access(self.privacy, task.project_id)
        request = TestRequest(
            operation_id=task.operation_id, project_id=task.project_id, artifact_refs=task.inputs["artifact_refs"],
        )
        candidates = tuple(request.artifact_refs)
        validation = _port_output(ValidationResult, self.runner.test(request))
        _check_cancelled(is_cancelled)
        if tuple(request.artifact_refs) != candidates:
            raise _fail(ErrorCode.INVALID_OUTPUT, "El runtime cambió las referencias durante la validación.")
        if validation.passed:
            blueprint = Blueprint.model_validate(_prior(task, AgentRole.ARCHITECT))
            if self.require_security:
                recorded = blueprint.security_profile
                profile = profile_for(
                    blueprint.format, public=self.privacy.public_input_confirmed,
                    extra=tuple(recorded.required_ids) if recorded else (),
                )
                if not security_approved(profile, validation.security, list(candidates)):
                    return _result(task, validation=ValidationResult(
                        passed=False,
                        checks=["Falta evidencia independiente obligatoria de seguridad para este candidato."],
                        security=validation.security,
                    ))
            reported = {re.split(r"[:\s]", line, maxsplit=1)[0].casefold() for line in validation.checks}
            if not {criterion.id.casefold() for criterion in blueprint.acceptance_criteria} <= reported:
                raise _fail(ErrorCode.INVALID_OUTPUT, "La aprobación no identifica todos los criterios del blueprint.")
        elif validation.repairable and not validation.checks:
            raise _fail(ErrorCode.INVALID_OUTPUT, "La reparación requiere un hallazgo verificable.")
        return _result(task, validation=validation)


def create_specialized_agents(
    *, model: ModelProvider, search: SearchProvider, build: BuildRunner, test: TestRunner,
    privacy: PrivacyPolicy | None = None,
    environment: EnvironmentExplorer | None = None,
    source_reader: PublicSourceReader | None = None,
    inference_timeouts: InferenceTimeouts | None = None,
    acceptance_catalog: AcceptanceCatalog | None = None,
    require_security: bool = False,
    security_by_format: Mapping[SoftwareFormat, tuple[SecurityControlId, ...]] | None = None,
) -> AgentSet:
    policy = privacy if privacy is not None else PrivacyPolicy()
    timeouts = inference_timeouts if inference_timeouts is not None else InferenceTimeouts()
    developer = Developer(build, policy)
    return AgentSet(
        analyst=Analyst(model, policy, timeout_seconds=timeouts.analyst),
        researcher=Researcher(model, search, policy, source_reader, timeout_seconds=timeouts.researcher),
        architect=Architect(
            model, policy, environment, timeout_seconds=timeouts.architect, acceptance_catalog=acceptance_catalog,
            require_security=require_security, security_by_format=security_by_format,
        ),
        builder=developer,
        repairer=_DeveloperRepair(developer),
        validator=Verifier(test, policy, require_security=require_security),
    )
