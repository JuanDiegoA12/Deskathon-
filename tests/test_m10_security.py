from timba.security import Exposure, profile_for, security_approved
from timba.storage import SQLiteStore


def test_profile_requires_format_specific_evidence_and_never_trusts_a_green_claim():
    script = profile_for("cli", public=False)
    web = profile_for("web_app", public=True)
    assert script.exposure is Exposure.LOCAL
    assert "web_access" not in script.required_ids
    assert {"input_boundary", "artifact_integrity"} <= script.required_ids
    assert {"web_access", "network_boundary"} <= web.required_ids
    assert not security_approved(script, None, ["candidate"])


def test_commit_gate_rejects_technical_approval_without_security(tmp_path):
    from dataclasses import replace

    from tests.test_specialized import Build, Checks, Model, Search, analysis, blueprint
    from timba.contracts import AgentResult, AgentRole, Stage, ValidationResult
    from timba.orchestrator import Orchestrator
    from timba.specialized import PrivacyPolicy, create_specialized_agents

    model = Model(analysis(), {"queries": [{"category": "documentation", "topics": ["conciliación"]}]}, blueprint("cli"))
    agents = create_specialized_agents(
        model=model, search=Search(), build=Build(), test=Checks(),
        privacy=PrivacyPolicy(model_is_local=True, runners_are_local=True, public_search_topics=("conciliación",)),
        require_security=True,
    )

    class TechnicalOnly:
        role = AgentRole.VALIDATOR

        def run(self, task, *, is_cancelled):
            return AgentResult(
                operation_id=task.operation_id, role=task.role, ok=True,
                validation=ValidationResult(passed=True, checks=["AC01: técnico aprobado"]),
            )

    store = SQLiteStore(tmp_path / "workflow.sqlite3")
    state = Orchestrator(store, replace(agents, validator=TechnicalOnly())).run(
        store.create("Conciliación sintética.").id,
    )

    assert "security_profile" not in model.requests[-1]["response_schema"]["properties"]
    assert state.results[AgentRole.ARCHITECT].outputs["security_profile"]["exposure"] == "local_process"
    assert state.stage == Stage.FAILED
    assert state.accepted_artifacts == []
    assert not state.results[AgentRole.VALIDATOR].validation.passed
    assert "seguridad" in state.results[AgentRole.VALIDATOR].validation.checks[0]


def test_known_credentials_are_not_forwarded_to_local_inference(tmp_path):
    from tests.test_specialized import Build, Checks, Model, Search
    from timba.contracts import Stage
    from timba.orchestrator import Orchestrator
    from timba.specialized import PrivacyPolicy, create_specialized_agents

    model = Model()
    store = SQLiteStore(tmp_path / "workspace.sqlite3")
    agents = create_specialized_agents(
        model=model, search=Search(), build=Build(), test=Checks(),
        privacy=PrivacyPolicy(model_is_local=True, public_search_topics=("conciliación",)),
        require_security=True,
    )
    placeholder = "fixture" * 4
    project = store.create(f"Solicitud con password={placeholder}")
    result = Orchestrator(store, agents).run(project.id)

    assert result.stage == Stage.FAILED
    assert "credenciales" in result.error.message
    assert placeholder not in result.error.message
    assert not model.requests
