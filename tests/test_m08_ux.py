from datetime import UTC, datetime

from fastapi.testclient import TestClient

from tests.helpers import ScriptedAgent, success
from timba.agents import AgentSet
from timba.api import create_app
from timba.contracts import AgentRole, ValidationResult
from timba.orchestrator import Orchestrator
from timba.storage import SQLiteStore


def project_client(tmp_path, *, analysis, research=None, design=None, passed=True):
    store = SQLiteStore(tmp_path / "projects.sqlite3")

    def agent(role, **payload):
        return ScriptedAgent(role, lambda task, _: success(task, **payload), [])

    agents = AgentSet(
        analyst=agent(AgentRole.ANALYST, outputs=analysis),
        researcher=agent(AgentRole.RESEARCHER, outputs=research or {}),
        architect=agent(AgentRole.ARCHITECT, outputs=design or {}),
        builder=agent(AgentRole.BUILDER, artifact_refs=["candidate-ref"]),
        validator=agent(
            AgentRole.VALIDATOR,
            validation=ValidationResult(passed=passed, checks=["AC01: Se comprobó la conciliación."]),
        ),
        repairer=agent(AgentRole.REPAIRER, artifact_refs=["repair-ref"]),
    )
    return TestClient(create_app(store, orchestrator=Orchestrator(store, agents)))


def findings_for(client):
    created = client.post("/projects", json={"brief": "Conciliar comprobantes."})
    assert created.status_code == 201
    project_url = f"/projects/{created.json()['id']}"
    return client.get(f"{project_url}/findings"), project_url


def test_findings_return_observed_sources_and_design_from_saved_results(tmp_path):
    client = project_client(
        tmp_path,
        analysis={"summary": "Conciliar.", "requirements": ["Cruzar comprobantes"]},
        research={
            "status": "results",
            "sources": [{
                "title": "Documentación pública",
                "url": "https://example.org/guia",
                "category": "documentation",
                "observed_at": datetime.now(UTC).isoformat(),
                "verification": "search_hit",
                "evidence": "Texto de la fuente que la interfaz no necesita.",
            }],
        },
        design={
            "format": "script",
            "approach": "build",
            "summary": "Conciliación mediante archivos tabulares.",
            "deliverables": ["Reporte de diferencias"],
            "acceptance_criteria": [
                {"id": "AC01", "description": "Conciliar comprobantes", "verification": "Comparar reportes"},
            ],
        },
    )
    response, project_url = findings_for(client)

    assert response.status_code == 200
    findings = response.json()
    assert findings["research"] == {
        "status": "results",
        "sources": [{
            "title": "Documentación pública",
            "url": "https://example.org/guia",
            "verification": "search_hit",
        }],
    }
    assert findings["design"] == {
        "format": "script",
        "approach": "build",
        "summary": "Conciliación mediante archivos tabulares.",
        "deliverables": ["Reporte de diferencias"],
        "acceptance_criteria": [
            {"id": "AC01", "description": "Conciliar comprobantes", "verification": "Comparar reportes"},
        ],
        "security_profile": None,
    }
    assert client.get("/projects").json()[0]["id"] == project_url.split("/")[-1]
    assert client.get(f"{project_url}/findings").json() == findings


def test_findings_explain_missing_information_without_exposing_a_candidate(tmp_path):
    client = project_client(
        tmp_path,
        analysis={"summary": "Falta un dato.", "requirements": [], "missing_indispensable": ["Período fiscal"]},
    )
    response, project_url = findings_for(client)

    assert response.status_code == 200
    assert response.json()["missing_information"] == ["Período fiscal"]
    assert response.json()["research"] is None
    assert client.get(project_url).json()["stage"] == "failed"
    assert client.get(f"{project_url}/delivery").status_code == 409


def test_failed_validation_exposes_checks_without_exposing_candidate_references(tmp_path):
    client = project_client(
        tmp_path,
        analysis={"summary": "Conciliar.", "requirements": ["Cruzar comprobantes"]},
        research={"status": "no_results"},
        passed=False,
    )
    response, project_url = findings_for(client)

    assert response.status_code == 200
    assert response.json()["validation_checks"] == ["AC01: Se comprobó la conciliación."]
    assert response.json()["research"] == {"status": "no_results", "sources": []}
    assert response.json()["design"] is None
    assert "candidate-ref" not in response.text
    assert client.get(f"{project_url}/result").status_code == 409
