"""Contratos públicos entre el núcleo y el runtime de Timba."""

import json
from enum import StrEnum
from typing import Annotated, Literal, Protocol, runtime_checkable
from uuid import UUID, uuid5

from pydantic import (
    AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, JsonValue,
    StrictBool, StringConstraints, model_serializer, model_validator,
)

def utf8_text(value: str) -> str:
    value.encode("utf-8")
    return value


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1), AfterValidator(utf8_text)]
Timeout = Annotated[float, Field(gt=0, le=3600, allow_inf_nan=False)]
RepairCount = Annotated[int, Field(ge=0, le=2)]


def finite_json_data(value: dict[str, JsonValue]) -> dict[str, JsonValue]:
    """Reject non-standard JSON before crossing a persistence boundary."""
    json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
    return value


JsonData = Annotated[dict[str, JsonValue], AfterValidator(finite_json_data)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ErrorCode(StrEnum):
    UNAVAILABLE = "unavailable"
    QUOTA_EXHAUSTED = "quota_exhausted"
    TIMEOUT = "timeout"
    INVALID_INPUT = "invalid_input"
    INVALID_OUTPUT = "invalid_output"
    CANCELLED = "cancelled"
    EXECUTION_FAILED = "execution_failed"
    VALIDATION_FAILED = "validation_failed"


class Failure(Contract):
    code: ErrorCode
    message: Text
    retryable: bool = False


class RuntimeFailure(Exception):
    """Expected infrastructure failure with a message safe for clients."""

    def __init__(self, failure: Failure):
        self.failure = failure
        super().__init__(failure.message)


class ModelRequest(Contract):
    operation_id: UUID
    prompt: Text
    model_hint: Text | None = None
    timeout_seconds: Timeout = 60


class ModelResponse(Contract):
    text: Text
    provider: Text
    model: Text


class SearchRequest(Contract):
    operation_id: UUID
    query: Text
    limit: Annotated[int, Field(ge=1, le=50)] = 10
    timeout_seconds: Timeout = 30


class SearchHit(Contract):
    title: Text
    url: Text
    excerpt: str = ""


class SearchResponse(Contract):
    hits: list[SearchHit] = Field(default_factory=list)


class BuildRequest(Contract):
    operation_id: UUID
    project_id: UUID
    specification: JsonData
    previous_artifacts: list[Text] = Field(default_factory=list)
    timeout_seconds: Timeout = 600


class BuildResponse(Contract):
    artifact_refs: Annotated[list[Text], Field(min_length=1)]


class TestRequest(Contract):
    operation_id: UUID
    project_id: UUID
    artifact_refs: Annotated[list[Text], Field(min_length=1)]
    timeout_seconds: Timeout = 300


SecurityControlId = Literal[
    "artifact_integrity", "input_boundary", "web_access", "network_boundary",
    "extension_permissions", "erp_isolation", "authorized_writes", "financial_integrity", "csv_formula",
]
Sha256 = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


class SecurityEvidence(Contract):
    control_id: SecurityControlId
    applicable: StrictBool
    severity: Literal["high", "critical"]
    result: Literal["passed", "failed", "not_run", "not_applicable"]
    evidence: Text
    limitation: Text


ScanTool = Literal["bandit", "pip-audit", "gitleaks", "semgrep"]
ScanSeverity = Literal["low", "medium", "high", "critical"]
ScanStatus = Literal["passed", "failed", "not_run", "not_applicable"]


class ScanFinding(Contract):
    rule_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,119}$")]
    severity: ScanSeverity
    path: Annotated[str, StringConstraints(max_length=180)] | None = None
    line: Annotated[int, Field(ge=1, le=1_000_000)] | None = None


class ScanReport(Contract):
    tool: ScanTool
    artifact_ref: Text
    artifact_sha256: Sha256
    status: ScanStatus
    required: StrictBool
    version: Annotated[str, StringConstraints(max_length=48)] | None = None
    evidence: Text
    findings: tuple[ScanFinding, ...] = ()

    @model_validator(mode="after")
    def consistent_status(self):
        if bool(self.findings) != (self.status == "failed"):
            raise ValueError("Solo un escaneo fallido contiene hallazgos.")
        if self.status in {"passed", "failed"} and self.version is None:
            raise ValueError("Una ejecución de escáner requiere una versión identificada.")
        return self

    @property
    def blocks(self) -> bool:
        return (self.required and self.status == "not_run") or any(
            finding.severity in {"high", "critical"} for finding in self.findings
        )


class SecurityReport(Contract):
    controls: tuple[SecurityEvidence, ...]
    artifact_digests: dict[Text, Sha256] = Field(default_factory=dict)
    scans: tuple[ScanReport, ...] = ()

    @model_serializer(mode="wrap")
    def omit_absent_scans(self, serialize):
        data = serialize(self)
        if not self.scans:
            data.pop("scans", None)
        return data


class ValidationResult(Contract):
    passed: bool
    repairable: bool = False
    checks: list[Text] = Field(default_factory=list)
    security: SecurityReport | None = None

    @model_serializer(mode="wrap")
    def omit_absent_security(self, serialize):
        data = serialize(self)
        if self.security is None:
            data.pop("security", None)
        return data

    @model_validator(mode="after")
    def valid_outcome(self):
        if self.passed and self.repairable:
            raise ValueError("A passing validation cannot require repair")
        return self


@runtime_checkable
class ModelProvider(Protocol):
    def generate(self, request: ModelRequest) -> ModelResponse: ...


@runtime_checkable
class SearchProvider(Protocol):
    def search(self, request: SearchRequest) -> SearchResponse: ...


@runtime_checkable
class BuildRunner(Protocol):
    def build(self, request: BuildRequest) -> BuildResponse: ...


@runtime_checkable
class TestRunner(Protocol):
    def test(self, request: TestRequest) -> ValidationResult: ...


class Stage(StrEnum):
    QUEUED = "queued"
    ANALYZING = "analyzing"
    RESEARCHING = "researching"
    DESIGNING = "designing"
    BUILDING = "building"
    VALIDATING = "validating"
    REPAIRING = "repairing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class AgentRole(StrEnum):
    ANALYST = "analyst"
    RESEARCHER = "researcher"
    ARCHITECT = "architect"
    BUILDER = "builder"
    VALIDATOR = "validator"
    REPAIRER = "repairer"


STAGE_ROLE = {
    Stage.ANALYZING: AgentRole.ANALYST,
    Stage.RESEARCHING: AgentRole.RESEARCHER,
    Stage.DESIGNING: AgentRole.ARCHITECT,
    Stage.BUILDING: AgentRole.BUILDER,
    Stage.VALIDATING: AgentRole.VALIDATOR,
    Stage.REPAIRING: AgentRole.REPAIRER,
}
TERMINAL_STAGES = frozenset({Stage.COMPLETED, Stage.FAILED, Stage.CANCELLED})


def operation_id_for(project_id: UUID, stage: Stage, attempt: int) -> UUID:
    return uuid5(project_id, f"{stage}:{attempt}")


class AgentTask(Contract):
    operation_id: UUID
    project_id: UUID
    stage: Stage
    brief: Text
    attempt: RepairCount = 0
    inputs: JsonData = Field(default_factory=dict)

    @model_validator(mode="after")
    def valid_stage(self):
        if self.stage not in STAGE_ROLE:
            raise ValueError("Stage does not dispatch an agent")
        if self.stage == Stage.REPAIRING and self.attempt == 0:
            raise ValueError("Repair attempts start at 1")
        return self

    @property
    def role(self) -> AgentRole:
        return STAGE_ROLE[self.stage]


class AgentResult(Contract):
    operation_id: UUID
    role: AgentRole
    ok: bool
    outputs: JsonData = Field(default_factory=dict)
    artifact_refs: list[Text] = Field(default_factory=list)
    validation: ValidationResult | None = None
    error: Failure | None = None

    @model_validator(mode="after")
    def valid_outcome(self):
        if self.ok:
            if self.error is not None:
                raise ValueError("Successful results cannot have an error")
            if (self.role == AgentRole.VALIDATOR) != (self.validation is not None):
                raise ValueError("Only a successful validator supplies validation")
            if self.role in {AgentRole.BUILDER, AgentRole.REPAIRER} and not self.artifact_refs:
                raise ValueError("A successful build or repair must return artifact references")
        elif self.error is None or self.outputs or self.artifact_refs or self.validation is not None:
            raise ValueError("Failed results must contain only error information")
        return self


class ProjectState(Contract):
    id: UUID
    brief: Text
    stage: Stage = Stage.QUEUED
    repairs: RepairCount = 0
    revision: Annotated[int, Field(ge=0)] = 0
    created_at: AwareDatetime
    updated_at: AwareDatetime
    results: dict[AgentRole, AgentResult] = Field(default_factory=dict)
    accepted_artifacts: list[Text] = Field(default_factory=list)
    error: Failure | None = None

    @model_validator(mode="after")
    def valid_delivery(self):
        if (self.stage in {Stage.FAILED, Stage.CANCELLED}) != (self.error is not None):
            raise ValueError("Only failed and cancelled projects carry a terminal error")
        if self.stage == Stage.COMPLETED:
            validator = self.results.get(AgentRole.VALIDATOR)
            candidate_stage = Stage.REPAIRING if self.repairs else Stage.BUILDING
            candidate = self.results.get(STAGE_ROLE[candidate_stage])
            if (
                validator is None
                or validator.role != AgentRole.VALIDATOR
                or validator.operation_id != operation_id_for(self.id, Stage.VALIDATING, self.repairs)
                or validator.validation is None
                or not validator.validation.passed
                or candidate is None
                or candidate.role != STAGE_ROLE[candidate_stage]
                or candidate.operation_id != operation_id_for(self.id, candidate_stage, self.repairs)
                or self.accepted_artifacts != candidate.artifact_refs
                or not self.accepted_artifacts
            ):
                raise ValueError("Completed projects require the validated artifact references")
        elif self.accepted_artifacts:
            raise ValueError("Only completed projects can deliver artifact references")
        return self


class ProjectEvent(Contract):
    project_id: UUID
    sequence: Annotated[int, Field(ge=0)]
    recorded_at: AwareDatetime
    kind: Text
    stage: Stage
    data: JsonData = Field(default_factory=dict)
