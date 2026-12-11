import json
import subprocess
import sys
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from tests.helpers import ScriptedAgent, success
from timba import storage
from timba.agents import AgentSet
from timba.api import create_app, create_default_app
from timba.cli import main
from timba.contracts import AgentRole, Stage, ValidationResult
from timba.orchestrator import Orchestrator
from timba.storage import SQLiteStore


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(SQLiteStore(tmp_path / "projects.sqlite3")))


def test_api_creates_and_reads_queued_project(client):
    response = client.post("/projects", json={"brief": "  Revisar retenciones  "})

    assert response.status_code == 201
    project = response.json()
    assert project["stage"] == "queued"
    assert project["brief"] == "Revisar retenciones"
    assert "results" not in project
    assert "accepted_artifacts" not in project
    assert client.get(f"/projects/{project['id']}").json() == project


def test_api_paginates_events_and_cancels_project(client):
    project_id = client.post("/projects", json={"brief": "Revisar retenciones"}).json()["id"]
    url = f"/projects/{project_id}"

    assert client.get(f"{url}/result").status_code == 409
    response = client.post(f"{url}/cancel")
    assert response.status_code == 200
    assert response.json()["stage"] == "cancelled"
    assert client.post(f"{url}/cancel").json() == response.json()
    assert client.get(f"{url}/result").status_code == 409

    events = client.get(f"{url}/events?limit=1").json()
    assert [event["sequence"] for event in events] == [0]
    events = client.get(f"{url}/events?after=0&limit=1").json()
    assert [(event["sequence"], event["stage"]) for event in events] == [(1, "cancelled")]


def test_api_rejects_unknown_projects_and_invalid_input(client):
    unknown = f"/projects/{uuid4()}"
    assert client.get(unknown).status_code == 404
    assert client.get(f"{unknown}/events").status_code == 404
    assert client.get(f"{unknown}/result").status_code == 404
    assert client.post(f"{unknown}/cancel").status_code == 404

    assert client.post("/projects", json={"brief": " "}).status_code == 422
    assert client.post("/projects", json={"brief": "Solicitud", "stage": "completed"}).status_code == 422
    assert client.get("/projects/invalid-id").status_code == 422
    assert client.get(f"{unknown}/events?after=-2").status_code == 422
    assert client.get(f"{unknown}/events?after={2**63}").status_code == 422
    assert client.get(f"{unknown}/events?limit=1001").status_code == 422


def test_api_import_does_not_open_configured_database(tmp_path, monkeypatch):
    database = tmp_path / "configured.sqlite3"
    monkeypatch.setenv("TIMBA_DB", str(database))
    token = "fixture_" * 5
    monkeypatch.setenv("TIMBA_API_TOKEN", token)

    process = subprocess.run([sys.executable, "-c", "import timba.api"], capture_output=True, text=True)

    assert process.returncode == 0, process.stderr
    assert not database.exists()
    client = TestClient(
        create_default_app(), base_url="http://127.0.0.1:8000", client=("127.0.0.1", 50000),
        headers={"Authorization": f"Bearer {token}"},
    )
    response = client.post("/projects", json={"brief": "Solicitud"})
    assert response.status_code == 201
    assert SQLiteStore(database).get(UUID(response.json()["id"])).brief == "Solicitud"


def _agents(validation_passed=True):
    def agent(role, **payload):
        return ScriptedAgent(role, lambda task, _is_cancelled: success(task, **payload), [])

    return AgentSet(
        researcher=agent(AgentRole.RESEARCHER),
        architect=agent(AgentRole.ARCHITECT, outputs={"specification": {"name": "demo"}}),
        builder=agent(AgentRole.BUILDER, artifact_refs=["artifacts/demo.py"]),
        validator=agent(AgentRole.VALIDATOR, validation=ValidationResult(passed=validation_passed)),
        repairer=agent(AgentRole.REPAIRER, artifact_refs=["artifacts/demo.py"]),
    )


def _failing_agents():
    return _agents(validation_passed=False)


def test_api_background_run_makes_validated_result_available(tmp_path):
    store = SQLiteStore(tmp_path / "projects.sqlite3")
    client = TestClient(create_app(store, orchestrator=Orchestrator(store, _agents())))
    response = client.post("/projects", json={"brief": "Revisar retenciones"})

    assert response.status_code == 201
    project = response.json()
    assert project["stage"] == "queued"
    url = f"/projects/{project['id']}"
    state = client.get(url).json()
    assert state["stage"] == "completed"
    assert "accepted_artifacts" not in state
    assert "results" not in state
    result = client.get(f"{url}/result")
    assert result.status_code == 200
    assert result.json() == {"project_id": project["id"], "artifact_refs": ["artifacts/demo.py"]}
    assert client.post(f"{url}/cancel").status_code == 409


def test_api_background_run_leaves_execution_to_existing_worker(tmp_path, monkeypatch):
    store = SQLiteStore(tmp_path / "projects.sqlite3")
    orchestrator = Orchestrator(store, _agents())
    client = TestClient(create_app(store, orchestrator=orchestrator))
    project_id = uuid4()
    monkeypatch.setattr(storage, "uuid4", lambda: project_id)

    with store.execution(project_id) as acquired:
        assert acquired
        response = client.post("/projects", json={"brief": "Revisar retenciones"})
        assert response.status_code == 201
        assert store.get(project_id).stage is Stage.QUEUED
    assert orchestrator.run(project_id).stage is Stage.COMPLETED


def test_cli_creates_project_as_json_and_reports_errors(tmp_path):
    command = [sys.executable, "-m", "timba", "--db", str(tmp_path / "projects.sqlite3")]
    created = subprocess.run(command + ["create", "Revisar retenciones"], capture_output=True, text=True)

    assert created.returncode == 0, created.stderr
    project = json.loads(created.stdout)
    assert (project["brief"], project["stage"]) == ("Revisar retenciones", "queued")
    shown = subprocess.run(command + ["show", project["id"]], capture_output=True, text=True)
    assert shown.returncode == 0, shown.stderr
    assert json.loads(shown.stdout)["id"] == project["id"]

    pending = subprocess.run(command + ["result", project["id"]], capture_output=True, text=True)
    assert pending.returncode != 0
    assert "queued" in pending.stderr
    assert not pending.stdout

    missing = subprocess.run(command + ["show", str(uuid4())], capture_output=True, text=True)
    assert missing.returncode != 0
    assert missing.stderr and not missing.stdout


def test_cli_run_loads_explicit_agents_factory(tmp_path, capsys):
    path = tmp_path / "projects.sqlite3"
    project = SQLiteStore(path).create("Revisar retenciones")
    command = ["--db", str(path)]
    with pytest.raises(SystemExit) as error:
        main(command + ["run", str(project.id)])
    assert error.value.code == 2
    assert "--agents" in capsys.readouterr().err

    assert main(command + ["run", str(project.id), "--agents", f"{__name__}:_agents"]) == 0
    assert json.loads(capsys.readouterr().out)["stage"] == "completed"

    assert main(command + ["result", str(project.id)]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "project_id": str(project.id), "artifact_refs": ["artifacts/demo.py"],
    }


def test_cli_run_reports_rejected_result_as_failure(tmp_path, capsys):
    path = tmp_path / "projects.sqlite3"
    project = SQLiteStore(path).create("Revisar retenciones")
    command = ["--db", str(path), "run", str(project.id), "--agents", f"{__name__}:_failing_agents"]

    assert main(command) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["stage"] == "failed"
    assert result["error"]["code"] == "validation_failed"
