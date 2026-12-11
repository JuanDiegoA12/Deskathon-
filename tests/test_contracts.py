from uuid import uuid4

import pytest
from pydantic import ValidationError

from timba.contracts import (
    AgentResult, AgentRole, AgentTask, BuildRunner, ErrorCode, Failure,
    ModelProvider, ModelRequest, ModelResponse, SearchProvider, Stage, TestRunner as RuntimeTestRunner,
    ValidationResult,
)


def test_model_request_round_trip_and_unknown_fields():
    request = ModelRequest(operation_id=uuid4(), prompt=" Resume la evidencia ", timeout_seconds=30)
    assert request.prompt == "Resume la evidencia"
    assert ModelRequest.model_validate_json(request.model_dump_json()) == request
    with pytest.raises(ValidationError):
        ModelRequest(operation_id=uuid4(), prompt=" ", timeout_seconds=0)
    with pytest.raises(ValidationError):
        ModelResponse(text="resultado", provider="local", model="m", token="unexpected")


def test_runtime_ports_are_structural():
    class Runtime:
        def generate(self, request): ...
        def search(self, request): ...
        def build(self, request): ...
        def test(self, request): ...

    assert all(isinstance(Runtime(), port) for port in (ModelProvider, SearchProvider, BuildRunner, RuntimeTestRunner))


def test_agent_task_maps_stage_to_role_and_bounds_repairs():
    task = AgentTask(
        operation_id=uuid4(), project_id=uuid4(), stage=Stage.REPAIRING,
        brief="Reparar la aplicación", attempt=2,
    )
    assert task.role is AgentRole.REPAIRER
    with pytest.raises(ValidationError):
        AgentTask(
            operation_id=uuid4(), project_id=uuid4(), stage=Stage.REPAIRING,
            brief="Reparar la aplicación", attempt=3,
        )
    with pytest.raises(ValidationError):
        AgentTask(
            operation_id=uuid4(), project_id=uuid4(), stage=Stage.REPAIRING,
            brief="Reparar la aplicación", attempt=0,
        )


def test_agent_result_requires_coherent_outcome():
    ident = uuid4()
    error = Failure(code=ErrorCode.QUOTA_EXHAUSTED, message="Cuota agotada.")
    with pytest.raises(ValidationError):
        AgentResult(operation_id=ident, role=AgentRole.BUILDER, ok=True, error=error)
    with pytest.raises(ValidationError):
        AgentResult(operation_id=ident, role=AgentRole.BUILDER, ok=False)
    with pytest.raises(ValidationError):
        AgentResult(operation_id=ident, role=AgentRole.VALIDATOR, ok=True)
    with pytest.raises(ValidationError):
        ValidationResult(passed=True, repairable=True)
    assert not ValidationResult(passed=False, checks=["pruebas fallidas"]).repairable


def test_project_state_cannot_publish_unvalidated_artifacts():
    from datetime import UTC, datetime

    from timba.contracts import ProjectState

    now = datetime.now(UTC)
    with pytest.raises(ValidationError):
        ProjectState(
            id=uuid4(), brief="Verificar el resultado", stage=Stage.FAILED,
            created_at=now, updated_at=now, accepted_artifacts=["artifact:unvalidated"],
            error=Failure(code=ErrorCode.VALIDATION_FAILED, message="Validación negativa."),
        )


def test_repaired_artifact_requires_validation_of_the_current_attempt():
    from datetime import UTC, datetime
    from uuid import uuid5

    from timba.contracts import ProjectState

    project_id = uuid4()
    now = datetime.now(UTC)
    results = {
        AgentRole.REPAIRER: AgentResult(
            operation_id=uuid5(project_id, "repairing:1"), role=AgentRole.REPAIRER,
            ok=True, artifact_refs=["artifact:repaired"],
        ),
        AgentRole.VALIDATOR: AgentResult(
            operation_id=uuid5(project_id, "validating:0"), role=AgentRole.VALIDATOR,
            ok=True, validation=ValidationResult(passed=True),
        ),
    }
    with pytest.raises(ValidationError):
        ProjectState(
            id=project_id, brief="Comprobar qué versión fue validada", stage=Stage.COMPLETED,
            repairs=1, created_at=now, updated_at=now, accepted_artifacts=["artifact:repaired"],
            results=results,
        )
