from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4

import pytest

from tests.helpers import ScriptedAgent, success
from timba.agents import AgentSet
from timba.contracts import AgentRole, ErrorCode, Failure, RuntimeFailure, Stage, ValidationResult
from timba.orchestrator import Orchestrator, ProjectBusy
from timba.storage import SQLiteStore

BRIEF = "Generar un informe de conciliación."
INITIAL_ARTIFACT = "artifact:initial"


def scripted_agents(calls, *, builder=None, validator=None):
    return AgentSet(
        researcher=ScriptedAgent(AgentRole.RESEARCHER, lambda task, _: success(task), calls),
        architect=ScriptedAgent(AgentRole.ARCHITECT, lambda task, _: success(task), calls),
        builder=ScriptedAgent(
            AgentRole.BUILDER,
            builder or (lambda task, _: success(task, artifact_refs=[INITIAL_ARTIFACT])),
            calls,
        ),
        validator=ScriptedAgent(
            AgentRole.VALIDATOR,
            validator or (lambda task, _: success(task, validation=ValidationResult(passed=True))),
            calls,
        ),
        repairer=ScriptedAgent(
            AgentRole.REPAIRER,
            lambda task, _: success(task, artifact_refs=[f"artifact:repair-{task.attempt}"]),
            calls,
        ),
    )


@pytest.fixture
def project(tmp_path):
    path = tmp_path / "timba.sqlite"
    store = SQLiteStore(path)
    return path, store, store.create(BRIEF).id


def test_accepts_only_validated_artifacts_and_persists_the_event_history(project):
    path, store, project_id = project
    calls = []

    def validate(task, _):
        state = store.get(project_id)
        assert state.stage == Stage.VALIDATING
        assert state.accepted_artifacts == []
        assert state.results[AgentRole.BUILDER].artifact_refs == [INITIAL_ARTIFACT]
        return success(task, validation=ValidationResult(passed=True, checks=["Cálculo verificado."]))

    Orchestrator(store, scripted_agents(calls, validator=validate)).run(project_id)

    completed = store.get(project_id)
    assert completed.stage == Stage.COMPLETED
    assert completed.accepted_artifacts == [INITIAL_ARTIFACT]
    assert completed.repairs == 0
    assert completed.error is None
    assert completed.results[AgentRole.VALIDATOR].validation.passed
    assert [(task.stage, task.attempt) for task in calls] == [
        (Stage.RESEARCHING, 0),
        (Stage.DESIGNING, 0),
        (Stage.BUILDING, 0),
        (Stage.VALIDATING, 0),
    ]
    assert all(task.project_id == project_id and task.brief == BRIEF for task in calls)
    assert len({task.operation_id for task in calls}) == len(calls)

    events = store.events(project_id)
    assert [event.sequence for event in events] == list(range(completed.revision + 1))
    assert all(event.project_id == project_id for event in events)
    assert events[0].stage == Stage.QUEUED
    assert events[-1].stage == Stage.COMPLETED
    assert {task.stage for task in calls} <= {event.stage for event in events}

    reopened = SQLiteStore(path)
    assert reopened.get(project_id) == completed
    assert reopened.events(project_id) == events
    assert reopened.events(project_id, after=1, limit=2) == events[2:4]


@pytest.mark.parametrize("passes_on_last_attempt", [True, False], ids=["passes", "exhausted"])
def test_revalidates_each_repair_and_stops_after_two(project, passes_on_last_attempt):
    _, store, project_id = project
    calls = []

    def validate(task, _):
        assert store.get(project_id).accepted_artifacts == []
        passed = passes_on_last_attempt and task.attempt == 2
        return success(task, validation=ValidationResult(passed=passed, repairable=not passed))

    Orchestrator(store, scripted_agents(calls, validator=validate)).run(project_id)

    assert [(task.stage, task.attempt) for task in calls[2:]] == [
        (Stage.BUILDING, 0),
        (Stage.VALIDATING, 0),
        (Stage.REPAIRING, 1),
        (Stage.VALIDATING, 1),
        (Stage.REPAIRING, 2),
        (Stage.VALIDATING, 2),
    ]
    state = store.get(project_id)
    assert state.repairs == 2
    if passes_on_last_attempt:
        assert state.stage == Stage.COMPLETED
        assert state.accepted_artifacts == ["artifact:repair-2"]
    else:
        assert state.stage == Stage.FAILED
        assert state.error.code == ErrorCode.VALIDATION_FAILED
        assert state.accepted_artifacts == []


def test_unrepairable_validation_fails_without_a_repair(project):
    _, store, project_id = project
    calls = []

    def validate(task, _):
        return success(task, validation=ValidationResult(passed=False))

    Orchestrator(store, scripted_agents(calls, validator=validate)).run(project_id)

    state = store.get(project_id)
    assert state.stage == Stage.FAILED
    assert state.error.code == ErrorCode.VALIDATION_FAILED
    assert state.repairs == 0
    assert state.accepted_artifacts == []
    assert [task.role for task in calls].count(AgentRole.VALIDATOR) == 1
    assert AgentRole.REPAIRER not in [task.role for task in calls]


def test_cancellation_is_visible_to_the_agent_and_discards_late_output(project):
    path, store, project_id = project
    calls = []
    control_store = SQLiteStore(path)

    def build(task, is_cancelled):
        assert not is_cancelled()
        control_store.cancel(project_id)
        assert is_cancelled()
        return success(task, artifact_refs=[INITIAL_ARTIFACT])

    Orchestrator(store, scripted_agents(calls, builder=build)).run(project_id)

    state = store.get(project_id)
    assert state.stage == Stage.CANCELLED
    assert state.accepted_artifacts == []
    assert AgentRole.BUILDER not in state.results
    assert calls[-1].role == AgentRole.BUILDER
    assert store.events(project_id)[-1].stage == Stage.CANCELLED


def test_refuses_a_concurrent_run_of_the_same_project(project):
    path, store, project_id = project
    calls = []
    building = Event()
    finish_build = Event()

    def build(task, _):
        building.set()
        assert finish_build.wait(timeout=5)
        return success(task, artifact_refs=[INITIAL_ARTIFACT])

    active = Orchestrator(store, scripted_agents(calls, builder=build))
    duplicate_calls = []
    duplicate = Orchestrator(SQLiteStore(path), scripted_agents(duplicate_calls))
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(active.run, project_id)
        try:
            assert building.wait(timeout=5)
            with pytest.raises(ProjectBusy):
                duplicate.run(project_id)
        finally:
            finish_build.set()
        pending.result(timeout=5)

    assert duplicate_calls == []
    assert store.get(project_id).stage == Stage.COMPLETED


def test_runtime_failure_during_validation_preserves_the_public_error(project):
    _, store, project_id = project
    calls = []
    failure = Failure(code=ErrorCode.QUOTA_EXHAUSTED, message="Cuota agotada.", retryable=True)

    def validate(task, _):
        raise RuntimeFailure(failure)

    Orchestrator(store, scripted_agents(calls, validator=validate)).run(project_id)

    state = store.get(project_id)
    assert state.stage == Stage.FAILED
    assert state.error == failure
    assert state.accepted_artifacts == []
    assert state.repairs == 0
    assert calls[-1].role == AgentRole.VALIDATOR


@pytest.mark.parametrize("invalid", ["schema", "operation"], ids=["missing-artifacts", "wrong-operation"])
def test_rejects_invalid_agent_payload_before_validating(project, invalid):
    _, store, project_id = project
    calls = []

    def build(task, _):
        if invalid == "schema":
            return {"operation_id": task.operation_id, "role": task.role, "ok": True}
        return success(task, artifact_refs=[INITIAL_ARTIFACT]).model_copy(
            update={"operation_id": uuid4()}
        )

    Orchestrator(store, scripted_agents(calls, builder=build)).run(project_id)

    state = store.get(project_id)
    assert state.stage == Stage.FAILED
    assert state.error.code == ErrorCode.INVALID_OUTPUT
    assert state.accepted_artifacts == []
    assert calls[-1].role == AgentRole.BUILDER


def test_resuming_uses_the_same_operation_id_without_repeating_completed_stages(project):
    path, store, project_id = project
    interrupted_calls = []

    def interrupted_build(_task, _is_cancelled):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        Orchestrator(store, scripted_agents(interrupted_calls, builder=interrupted_build)).run(project_id)
    checkpoint = store.get(project_id)
    assert checkpoint.stage == Stage.BUILDING
    assert checkpoint.accepted_artifacts == []
    resumed_calls = []
    reopened = SQLiteStore(path)
    completed = Orchestrator(reopened, scripted_agents(resumed_calls)).run(project_id)
    assert completed.stage == Stage.COMPLETED
    assert [task.role for task in resumed_calls] == [AgentRole.BUILDER, AgentRole.VALIDATOR]
    assert resumed_calls[0].operation_id == interrupted_calls[-1].operation_id


def test_validation_cannot_replace_candidate_references(project):
    _, store, project_id = project

    def validate(task, _):
        task.inputs["artifact_refs"][0] = "artifact:unrelated"
        return success(task, validation=ValidationResult(passed=True))

    result = Orchestrator(store, scripted_agents([], validator=validate)).run(project_id)
    assert result.stage == Stage.FAILED
    assert result.error.code == ErrorCode.INVALID_OUTPUT
    assert result.accepted_artifacts == []


def test_non_serializable_agent_output_fails_without_blocking_the_checkpoint(project):
    _, store, project_id = project

    def build(task, _):
        return success(task, artifact_refs=[INITIAL_ARTIFACT], outputs={"detail": chr(0xD800)})

    result = Orchestrator(store, scripted_agents([], builder=build)).run(project_id)
    assert result.stage == Stage.FAILED
    assert result.error.code == ErrorCode.INVALID_OUTPUT
    assert result.accepted_artifacts == []
    assert store.events(project_id)[-1].stage == Stage.FAILED
