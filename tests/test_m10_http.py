import asyncio
from hashlib import sha256
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from tests.test_m04 import runtime as fixture_runtime
from timba.api import create_app, create_default_app
from timba.contracts import (
    AgentResult, AgentRole, ErrorCode, Failure, SecurityEvidence, SecurityReport, Stage, ValidationResult,
    operation_id_for,
)
from timba.storage import SQLiteStore
from timba.web_runtime import ArtifactDownload


FIXTURE_ARTIFACT_REF = "fixture-artifact-ref"


@pytest.fixture
def client(tmp_path):
    app = create_app(SQLiteStore(tmp_path / "projects.sqlite3"))
    return TestClient(app, base_url="http://127.0.0.1:8000", raise_server_exceptions=False)


@pytest.mark.parametrize(
    ("headers", "expected_status"),
    [
        ({"Host": "other.example:8000"}, 400),
        ({"Host": "127.0.0.1.invalid:8000"}, 400),
        ({"Host": "127.0.0.1:8000.invalid"}, 400),
        ({"Origin": "http://127.0.0.1:8001"}, 403),
        ({"Origin": "https://127.0.0.1:8000"}, 403),
        ({"Origin": "null"}, 403),
        ({"Sec-Fetch-Site": "same-site"}, 403),
        ({"Sec-Fetch-Site": "cross-site"}, 403),
    ],
)
def test_local_boundary_rejects_untrusted_request_context(client, headers, expected_status):
    response = client.post("/projects", headers=headers, json={"brief": "Solicitud"})

    assert response.status_code == expected_status
    assert "access-control-allow-origin" not in response.headers
    assert client.get("/projects").json() == []


def test_local_boundary_accepts_matching_origin_and_preserves_project_workflow(client):
    headers = {"Origin": "http://127.0.0.1:8000", "Sec-Fetch-Site": "same-origin"}
    response = client.post("/projects", headers=headers, json={"brief": "Solicitud"})

    assert response.status_code == 201
    project_url = f"/projects/{response.json()['id']}"
    assert client.get(project_url).json()["brief"] == "Solicitud"
    assert client.post(f"{project_url}/cancel").json()["stage"] == "cancelled"


def test_cross_origin_preflight_and_project_reads_are_denied(client):
    headers = {"Origin": "https://other.example", "Access-Control-Request-Method": "POST"}

    for response in (client.options("/projects", headers=headers), client.get("/projects", headers=headers)):
        assert response.status_code == 403
        assert "access-control-allow-origin" not in response.headers


def test_validation_replies_do_not_reflect_submitted_data(client):
    private_value = "dato-privado-de-la-solicitud"
    response = client.post("/projects", json={"brief": {"inner": private_value}, private_value: "extra"})

    assert response.status_code == 422
    assert private_value not in response.text
    assert isinstance(response.json()["detail"], str)


def test_untrusted_media_type_is_rejected_before_processing(client):
    response = client.post("/projects", content=b'{"brief":"Solicitud"}', headers={"Content-Type": "text/plain"})

    assert response.status_code == 415
    assert client.get("/projects").json() == []


@pytest.mark.parametrize("path", ["/", "/assets/app.js", "/projects", f"/projects/{uuid4()}"])
def test_security_headers_cover_pages_assets_data_and_errors(client, path):
    response = client.get(path)

    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["cross-origin-resource-policy"] == "same-origin"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["cache-control"] == "no-store"


def test_declared_body_limit_precedes_json_parsing(client):
    response = client.post("/projects", json={"brief": "x" * (64 * 1024)})

    assert response.status_code == 413
    assert client.get("/projects").json() == []


def test_chunked_body_limit_stops_at_the_cap(tmp_path):
    store = SQLiteStore(tmp_path / "projects.sqlite3")
    app = create_app(store)
    sent = []
    chunks = [b'{"brief":"' + b"x" * (32 * 1024), b"x" * (32 * 1024), b'"}']

    async def receive():
        body = chunks.pop(0)
        return {"type": "http.request", "body": body, "more_body": bool(chunks)}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http", "method": "POST", "scheme": "http", "path": "/projects",
        "root_path": "", "headers": [(b"host", b"localhost:8000"), (b"content-type", b"application/json")],
        "query_string": b"", "client": ("127.0.0.1", 50000), "server": ("localhost", 8000),
    }
    asyncio.run(app(scope, receive, send))

    assert sent[0]["status"] == 413
    assert chunks == [b'"}']
    assert store.list_projects() == []


def test_unexpected_errors_hide_internal_details_and_keep_security_headers(client):
    @client.app.get("/fixture-failure")
    def fixture_failure():
        raise RuntimeError("/private/path/to/deployment")

    response = client.get("/fixture-failure")

    assert response.status_code == 500
    assert "/private/path" not in response.text
    assert isinstance(response.json()["detail"], str)
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("value", [None, "", "short", "test=token " * 4])
def test_default_factory_fails_closed_with_missing_or_invalid_token(tmp_path, monkeypatch, value):
    database = tmp_path / "projects.sqlite3"
    monkeypatch.setenv("TIMBA_DB", str(database))
    if value is None:
        monkeypatch.delenv("TIMBA_API_TOKEN", raising=False)
    else:
        monkeypatch.setenv("TIMBA_API_TOKEN", value)

    with pytest.raises(ValueError, match="TIMBA_API_TOKEN") as error:
        create_default_app()

    assert not value or value not in str(error.value)
    assert not database.exists()


def test_default_factory_requires_bearer_for_project_data_runtime_and_artifacts(tmp_path, monkeypatch):
    token = "fixture_" * 5
    monkeypatch.setenv("TIMBA_DB", str(tmp_path / "projects.sqlite3"))
    monkeypatch.setenv("TIMBA_API_TOKEN", token)
    client = TestClient(
        create_default_app(), base_url="http://127.0.0.1:8000", client=("127.0.0.1", 50000),
    )

    for path in ("/", "/assets/app.js", "/assets/app.css"):
        response = client.get(path)
        assert response.status_code == 200
        assert token not in response.text
        assert "set-cookie" not in response.headers

    for path in ("/runtime", "/projects", f"/projects/{uuid4()}/artifacts/0", "/openapi.json"):
        for headers in ({}, {"Authorization": "Bearer incorrect"}):
            response = client.get(path, headers=headers)
            assert response.status_code == 401
            assert response.headers["www-authenticate"] == "Bearer"
            assert "incorrect" not in response.text

    assert client.get(f"/projects?token={token}").status_code == 401
    assert client.post("/projects", json={"brief": "Rechazada"}).status_code == 401
    authorization = {"Authorization": f"Bearer {token}"}
    assert client.post("/projects", json={"brief": "Permitida"}, headers=authorization).status_code == 201
    assert [project["brief"] for project in client.get("/projects", headers=authorization).json()] == ["Permitida"]
    assert client.get("/runtime", headers=authorization).status_code == 200
    assert client.get("/runtime", headers={**authorization, "Origin": "https://other.example"}).status_code == 403


def test_default_factory_denies_non_loopback_clients_even_with_token(tmp_path, monkeypatch):
    token = "fixture_" * 5
    monkeypatch.setenv("TIMBA_DB", str(tmp_path / "projects.sqlite3"))
    monkeypatch.setenv("TIMBA_API_TOKEN", token)
    client = TestClient(
        create_default_app(), base_url="http://127.0.0.1:8000", client=("192.0.2.1", 50000),
    )

    response = client.get("/projects", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 403


def record_fixture_result(store, draft, report, *, passed):
    store.transition(
        draft, Stage.COMPLETED if passed else Stage.FAILED, "fixture_completion",
        changes={
            "results": {
                AgentRole.BUILDER: AgentResult(
                    operation_id=operation_id_for(draft.id, Stage.BUILDING, 0), role=AgentRole.BUILDER,
                    ok=True, artifact_refs=[FIXTURE_ARTIFACT_REF],
                ),
                AgentRole.VALIDATOR: AgentResult(
                    operation_id=operation_id_for(draft.id, Stage.VALIDATING, 0), role=AgentRole.VALIDATOR,
                    ok=True, validation=ValidationResult(passed=passed, security=report),
                ),
            },
            "accepted_artifacts": [FIXTURE_ARTIFACT_REF] if passed else [],
            "error": None if passed else Failure(code=ErrorCode.VALIDATION_FAILED, message="Validación rechazada."),
        },
    )


@pytest.mark.parametrize("passed", [False, True])
def test_http_projects_show_security_evidence_without_releasing_failed_candidates(tmp_path, passed):
    store = SQLiteStore(tmp_path / "projects.sqlite3")
    draft = store.create("Solicitud")
    check = SecurityEvidence(
        control_id="artifact_integrity", applicable=True, severity="critical", result="passed" if passed else "failed",
        evidence="Observación sintética del artefacto.", limitation="Prueba controlada.",
    )
    report = SecurityReport(controls=(check,), artifact_digests={FIXTURE_ARTIFACT_REF: "0" * 64})
    record_fixture_result(store, draft, report, passed=passed)
    client = TestClient(create_app(store))
    findings = client.get(f"/projects/{draft.id}/findings")
    delivery = client.get(f"/projects/{draft.id}/delivery")

    assert findings.status_code == 200
    assert findings.json()["security"] == {"controls": [check.model_dump(mode="json")], "artifact_digests": {}}
    assert FIXTURE_ARTIFACT_REF not in findings.text
    if passed:
        assert delivery.status_code == 200
        assert delivery.json()["security"] == report.model_dump(mode="json")
    else:
        assert delivery.status_code == 409
        assert FIXTURE_ARTIFACT_REF not in delivery.text


@pytest.mark.parametrize("mode", ["unchanged", "modified", "missing_digest", "legacy"])
def test_download_checks_the_persisted_seal_when_available(tmp_path, mode):
    content = b"artefacto sintetico sellado"
    returned = content if mode != "modified" else b"artefacto sintetico distinto"
    bindings = fixture_runtime(resolver=lambda *_args: ArtifactDownload("fixture.txt", returned))
    store = SQLiteStore(tmp_path / "projects.sqlite3")
    project = store.create("Solicitud")
    reserved = store.reserve_execution(project.id, {"runtime_id": bindings.runtime_id})
    report = None if mode == "legacy" else SecurityReport(
        controls=(), artifact_digests={} if mode == "missing_digest" else {FIXTURE_ARTIFACT_REF: sha256(content).hexdigest()},
    )
    record_fixture_result(store, reserved, report, passed=True)
    client = TestClient(create_app(store, runtime=bindings))

    response = client.get(f"/projects/{project.id}/artifacts/0")

    if mode in {"unchanged", "legacy"}:
        assert response.status_code == 200
        assert response.content == content
        assert response.headers["content-disposition"] == 'attachment; filename="fixture.txt"'
    else:
        assert response.status_code == 502
        assert returned not in response.content
        assert FIXTURE_ARTIFACT_REF not in response.text
