"""Offline adapters used solely to exercise the shared runtime boundary."""

from tests.helpers import ScriptedAgent, success
from timba.agents import AgentSet
from timba.contracts import (
    AgentRole, BuildRequest, BuildResponse, ModelRequest, ModelResponse, SearchHit,
    SearchRequest, SearchResponse, Stage, TestRequest as RuntimeTestRequest, ValidationResult,
)
from timba.orchestrator import Orchestrator
from timba.storage import SQLiteStore


class MockRuntime:
    def generate(self, request: ModelRequest) -> ModelResponse:
        return ModelResponse(text=f"Diseño simulado: {request.prompt}", provider="mock", model="offline")

    def search(self, request: SearchRequest) -> SearchResponse:
        return SearchResponse(hits=[SearchHit(title=request.query, url="https://example.invalid/check")])

    def build(self, request: BuildRequest) -> BuildResponse:
        assert request.specification["provider"] == "mock"
        return BuildResponse(artifact_refs=[f"mock:artifact:{request.project_id}"])

    def test(self, request: RuntimeTestRequest) -> ValidationResult:
        assert request.artifact_refs == [f"mock:artifact:{request.project_id}"]
        return ValidationResult(passed=True, checks=["Validación simulada."])


def test_run_uses_offline_adapters_through_all_runtime_ports(tmp_path):
    runtime = MockRuntime()
    calls = []

    def research(task, _):
        result = runtime.search(SearchRequest(operation_id=task.operation_id, query=task.brief))
        return success(task, outputs=result.model_dump(mode="json"))

    def design(task, _):
        evidence = task.inputs["results"]["researcher"]["outputs"]["hits"]
        request = ModelRequest(operation_id=task.operation_id, prompt=evidence[0]["title"])
        return success(task, outputs=runtime.generate(request).model_dump(mode="json"))

    def build(task, _):
        request = BuildRequest(
            operation_id=task.operation_id,
            project_id=task.project_id,
            specification=task.inputs["results"]["architect"]["outputs"],
        )
        return success(task, artifact_refs=runtime.build(request).artifact_refs)

    def validate(task, _):
        request = RuntimeTestRequest(
            operation_id=task.operation_id, project_id=task.project_id, artifact_refs=task.inputs["artifact_refs"]
        )
        return success(task, validation=runtime.test(request))

    def unexpected_repair(_task, _):
        raise AssertionError("A passing validation cannot need repair")

    agents = AgentSet(
        researcher=ScriptedAgent(AgentRole.RESEARCHER, research, calls),
        architect=ScriptedAgent(AgentRole.ARCHITECT, design, calls),
        builder=ScriptedAgent(AgentRole.BUILDER, build, calls),
        validator=ScriptedAgent(AgentRole.VALIDATOR, validate, calls),
        repairer=ScriptedAgent(AgentRole.REPAIRER, unexpected_repair, calls),
    )
    store = SQLiteStore(tmp_path / "mock.sqlite3")
    project = store.create("Comprobar el runtime simulado")
    result = Orchestrator(store, agents).run(project.id)
    assert result.stage == Stage.COMPLETED
    assert result.accepted_artifacts == [f"mock:artifact:{project.id}"]
    assert [call.role for call in calls] == [
        AgentRole.RESEARCHER, AgentRole.ARCHITECT, AgentRole.BUILDER, AgentRole.VALIDATOR,
    ]
