import json
from dataclasses import replace
from sqlite3 import connect
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from tests.test_m04 import runtime as runtime_fixture
from tests.test_m10_http import FIXTURE_ARTIFACT_REF, record_fixture_result
from timba.api import create_app, create_default_app
from timba.cli import main
from timba.contracts import ScanFinding, ScanReport, SecurityReport
from timba.environment import AuthorizedResource
from timba.storage import SQLiteStore


def headers(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def setup(tmp_path):
    store = SQLiteStore(tmp_path / "projects.sqlite3")
    historical = store.create("Proyecto anterior")
    admin = store.bootstrap_admin("admin")
    operator = store.create_identity(admin.actor, "operador", "operator")
    another = store.create_identity(admin.actor, "otro", "operator")
    return store, historical, admin, operator, another


def client_for(store, **kwargs):
    return TestClient(
        create_app(store, profile="multiuser", **kwargs),
        base_url="http://127.0.0.1:8000", client=("127.0.0.1", 50000),
    )


def test_identity_separates_all_project_routes_and_keeps_legacy_private(setup):
    store, historical, admin, operator, another = setup
    client = client_for(store)
    own = headers(operator.token)
    other = headers(another.token)
    administrator = headers(admin.token)

    assert client.get("/").status_code == 200
    assert client.get("/identity").status_code == 401
    assert client.get("/identity", headers=own).json() == {
        "profile": "multiuser", "user_id": str(operator.actor.user_id), "name": "operador", "role": "operator",
    }
    assert client.get("/projects", headers=administrator).json() == []
    assert client.get(f"/projects/{historical.id}", headers=administrator).status_code == 404
    assert client.post("/projects", headers=own, json={"brief": "Privado", "owner_id": str(another.actor.user_id)}).status_code == 422
    created = client.post("/projects", headers=own, json={"brief": "Privado"}).json()
    project = f"/projects/{created['id']}"
    absent = f"/projects/{uuid4()}"
    assert client.get("/projects", headers=own).json() == [created]
    assert client.get("/projects", headers=other).json() == []
    for auth in (other, administrator):
        for path in ("", "/events", "/findings", "/execution", "/result", "/delivery", "/artifacts/0"):
            denial = client.get(project + path, headers=auth)
            assert denial.status_code == 404
            assert denial.json() == client.get(absent + path, headers=auth).json()
        assert client.get(f"/runtime?project_id={created['id']}", headers=auth).status_code == 404
        assert client.post(project + "/cancel", headers=auth).status_code == 404
        assert client.post(project + "/start", headers=auth, json={}).status_code == 404

    store.assign_legacy(admin.actor, historical.id, another.actor.user_id)
    assert client.get(f"/projects/{historical.id}", headers=other).status_code == 200
    assert client.get(f"/projects/{historical.id}", headers=own).status_code == 404
    assert client.post(project + "/cancel", headers=own).json()["stage"] == "cancelled"


def test_rotated_and_revoked_tokens_are_unusable_and_never_written(setup):
    store, _, admin, operator, _ = setup
    client = client_for(store)
    assert client.get("/identity", headers=headers(operator.token)).status_code == 200
    operator_store = store.for_actor(operator.actor)
    project = operator_store.create("Proyecto reservado")
    with pytest.raises(PermissionError):
        store.create_identity(operator.actor, "intruso", "admin")
    with pytest.raises(PermissionError):
        store.create_identity(replace(operator.actor, role=admin.actor.role), "intruso", "admin")
    with pytest.raises(ValueError):
        store.revoke_identity(admin.actor, admin.actor.user_id)
    rotated = store.rotate_identity(admin.actor, operator.actor.user_id)
    assert rotated.token != operator.token
    assert rotated.actor.user_id == operator.actor.user_id
    assert client.get("/identity", headers=headers(operator.token)).status_code == 401
    with pytest.raises(PermissionError):
        operator_store.get(project.id)
    assert client.get("/identity", headers=headers(rotated.token)).status_code == 200
    store.revoke_identity(admin.actor, operator.actor.user_id)
    assert client.get("/identity", headers=headers(rotated.token)).status_code == 401
    with connect(store.path) as db:
        contents = "\n".join(db.iterdump())
    for secret in (admin.token, operator.token, rotated.token):
        assert secret not in contents
    for action in ("identity_created", "credential_rotated", "credential_revoked"):
        assert action in contents


def test_multiuser_http_requires_loopback_and_one_individual_bearer(setup):
    store, _, _, operator, _ = setup
    client = client_for(store)
    auth = headers(operator.token)
    assert client.get("/identity", headers=[*auth.items(), *auth.items()]).status_code == 401
    assert client.get("/identity", headers={**auth, "Origin": "http://localhost:8001"}).status_code == 403
    external = TestClient(create_app(store, profile="multiuser"), base_url="http://127.0.0.1:8000")
    assert external.get("/identity", headers=auth).status_code == 403


def test_runtime_only_discloses_and_selects_project_scoped_resources(setup, tmp_path):
    store, historical, admin, operator, another = setup
    store.assign_legacy(admin.actor, historical.id, operator.actor.user_id)
    foreign = store.for_actor(another.actor).create("Solicitud privada")
    runtime = runtime_fixture(resources=(
        AuthorizedResource(id="compartido", path=tmp_path / "global.csv"),
        AuthorizedResource(id="propio", path=tmp_path / "own.csv", project_id=historical.id),
        AuthorizedResource(id="otro", path=tmp_path / "other.csv", project_id=foreign.id),
    ))
    client = client_for(store, runtime=runtime)
    auth = headers(operator.token)
    topic = {"public_search_topics": list(runtime.public_search_topics)}
    assert client.get("/runtime", headers=auth).json()["resources"] == []
    assert client.get(f"/runtime?project_id={historical.id}", headers=auth).json()["resources"] == [{"id": "propio"}]
    for resource in ("compartido", "otro"):
        response = client.post(f"/projects/{historical.id}/start", headers=auth, json={**topic, "resource_ids": [resource]})
        assert response.status_code == 422
    response = client.post(f"/projects/{historical.id}/start", headers=auth, json={**topic, "resource_ids": ["propio"]})
    assert response.status_code == 202
    assert client.get(f"/projects/{historical.id}", headers=auth).json()["revision"] > 1
    assert client.get(f"/projects/{foreign.id}", headers=headers(another.token)).json()["revision"] == 0


def test_cli_and_local_api_cannot_bypass_multiuser_database(setup, monkeypatch, capsys):
    store, historical, _, operator, another = setup
    path = ["--db", str(store.path)]
    monkeypatch.delenv("TIMBA_PROFILE", raising=False)
    monkeypatch.setenv("TIMBA_DB", str(store.path))
    monkeypatch.setenv("TIMBA_API_TOKEN", "m" * 43)
    assert main([*path, "show", str(historical.id)]) == 1
    with pytest.raises(ValueError):
        create_default_app()
    multiuser = [*path, "--profile", "multiuser"]
    assert main([*multiuser, "create", "Solicitud"]) == 1
    monkeypatch.setenv("TIMBA_USER_TOKEN", operator.token)
    assert main([*multiuser, "create", "Solicitud"]) == 0
    project_id = json.loads(capsys.readouterr().out)["id"]
    assert main([*multiuser, "run", project_id, "--agents", "module:factory"]) == 1
    monkeypatch.setenv("TIMBA_USER_TOKEN", another.token)
    assert main([*multiuser, "show", project_id]) == 1


def test_activation_blocks_an_already_open_local_app_and_deska(setup):
    from timba.runtime.deska import DeskaRequest, SQLiteDeskaIntake

    store, historical, admin, operator, _ = setup
    unactivated = SQLiteStore(store.path.with_name("local-before.sqlite3"))
    local_client = TestClient(create_app(unactivated))
    assert local_client.post("/projects", json={"brief": "Local"}).status_code == 201
    unactivated.bootstrap_admin("admin")
    assert local_client.get("/projects").status_code == 403
    assert local_client.post("/projects", json={"brief": "Local"}).status_code == 403
    store.assign_legacy(admin.actor, historical.id, operator.actor.user_id)
    intake = SQLiteDeskaIntake(store)
    request = DeskaRequest(request_id=uuid4(), brief=historical.brief, public=True)
    with pytest.raises(LookupError):
        intake(request, project_id=historical.id)
    with pytest.raises(PermissionError):
        store.create("Sin propietario")


def test_verified_downloads_remain_private_after_reopening_the_database(setup):
    from timba.web_runtime import ArtifactDownload

    store, historical, admin, operator, another = setup
    store.assign_legacy(admin.actor, historical.id, operator.actor.user_id)
    resolved_ids = []

    def resolve(project_id, reference):
        resolved_ids.append(project_id)
        return ArtifactDownload("entrega.zip", b"")

    bindings = runtime_fixture(resolver=resolve)
    client = client_for(store, runtime=bindings)
    own = headers(operator.token)
    project = f"/projects/{historical.id}"
    assert client.post(project + "/start", headers=own, json={
        "public_search_topics": list(bindings.public_search_topics),
    }).status_code == 202
    reopened = client_for(SQLiteStore(store.path), runtime=bindings)
    assert reopened.get(project, headers=own).json()["stage"] == "completed"
    assert reopened.get(project + "/artifacts/0", headers=headers(another.token)).status_code == 404
    assert resolved_ids == []
    assert reopened.get(project + "/artifacts/0", headers=own).status_code == 200
    assert resolved_ids == [historical.id]


def test_multiuser_requires_a_seal_before_resolving_a_legacy_artifact(setup):
    store, historical, admin, operator, _ = setup
    store.assign_legacy(admin.actor, historical.id, operator.actor.user_id)
    own = store.for_actor(operator.actor)

    def resolve(project_id, reference):
        pytest.fail("No se debe resolver un artefacto sin sello.")

    bindings = runtime_fixture(resolver=resolve)
    reserved = own.reserve_execution(historical.id, {"runtime_id": bindings.runtime_id})
    record_fixture_result(own, reserved, None, passed=True)
    client = client_for(store, runtime=bindings)
    response = client.get(f"/projects/{historical.id}/artifacts/0", headers=headers(operator.token))
    assert response.status_code == 502


def test_findings_project_scans_without_releasing_candidate_references(setup):
    store, historical, admin, operator, another = setup
    store.assign_legacy(admin.actor, historical.id, operator.actor.user_id)
    own = store.for_actor(operator.actor)
    digest = "a" * 64
    scan = ScanReport(
        tool="bandit", artifact_ref=FIXTURE_ARTIFACT_REF, artifact_sha256=digest,
        status="failed", required=True, version="1.8.3", evidence="Un hallazgo acotado.",
        findings=(ScanFinding(rule_id="B602", severity="high", path="src/task.py", line=8),),
    )
    report = SecurityReport(controls=(), artifact_digests={FIXTURE_ARTIFACT_REF: digest}, scans=(scan,))
    record_fixture_result(own, historical, report, passed=False)
    client = client_for(store)
    path = f"/projects/{historical.id}/findings"
    response = client.get(path, headers=headers(operator.token))
    assert response.status_code == 200
    entry, = response.json()["scans"]
    assert entry["findings"] == [{"rule_id": "B602", "severity": "high", "path": "src/task.py", "line": 8}]
    assert FIXTURE_ARTIFACT_REF not in response.text
    assert digest not in response.text
    assert client.get(path, headers=headers(another.token)).status_code == 404


def test_cli_admin_requires_credentials_and_explicit_legacy_owner(tmp_path, monkeypatch, capsys):
    store = SQLiteStore(tmp_path / "migration.sqlite3")
    historical = store.create("Solicitud local")
    cli = ["--db", str(store.path), "--profile", "multiuser"]
    assert main([*cli, "bootstrap-admin", "admin"]) == 0
    admin = json.loads(capsys.readouterr().out)
    assert main([*cli, "bootstrap-admin", "admin2"]) == 1
    assert main([*cli, "identity-create", "operador"]) == 1
    monkeypatch.setenv("TIMBA_USER_TOKEN", admin["token"])
    assert main([*cli, "identity-create", "operador"]) == 0
    operator = json.loads(capsys.readouterr().out)
    assert main([*cli, "legacy-list"]) == 0
    assert json.loads(capsys.readouterr().out) == [str(historical.id)]
    assert main([*cli, "assign-legacy", str(historical.id), operator["user_id"]]) == 0
    assert main([*cli, "assign-legacy", str(historical.id), admin["user_id"]]) == 1
    capsys.readouterr()
    monkeypatch.setenv("TIMBA_USER_TOKEN", operator["token"])
    assert main([*cli, "identity-create", "intruso", "--role", "admin"]) == 1
    assert main([*cli, "show", str(historical.id)]) == 0


def test_frozen_validation_plan_is_first_write_wins_and_project_scoped(setup):
    store, historical, admin, operator, another = setup
    store.assign_legacy(admin.actor, historical.id, operator.actor.user_id)
    own = store.for_actor(operator.actor)
    other = store.for_actor(another.actor)
    assert own.get_validation_plan(historical.id) is None
    assert own.freeze_validation_plan(historical.id, {"plan": "autorizado"}) == {"plan": "autorizado"}
    assert own.freeze_validation_plan(historical.id, {"plan": "manipulado"}) == {"plan": "autorizado"}
    with pytest.raises(LookupError):
        other.get_validation_plan(historical.id)
    with pytest.raises(LookupError):
        other.freeze_validation_plan(historical.id, {})


def test_background_ports_can_read_only_the_reserved_project(setup):
    store, historical, admin, operator, another = setup
    store.assign_legacy(admin.actor, historical.id, operator.actor.user_id)
    own = store.for_actor(operator.actor)
    sibling = own.create("Proyecto propio, sin reserva")
    foreign = store.for_actor(another.actor).create("Proyecto ajeno")
    raw = SQLiteStore(store.path)
    base = runtime_fixture()
    observed = []

    class ScopedBuild:
        def build(self, request):
            observed.append(raw.get(request.project_id).id)
            for project_id in (sibling.id, foreign.id):
                with pytest.raises(LookupError):
                    raw.get(project_id)
                with pytest.raises(LookupError):
                    own.get(project_id)
            return base.build.build(request)

    bindings = replace(base, build=ScopedBuild())
    client = client_for(store, runtime=bindings)
    response = client.post(f"/projects/{historical.id}/start", headers=headers(operator.token), json={
        "public_search_topics": list(bindings.public_search_topics),
    })
    assert response.status_code == 202
    assert observed == [historical.id]
    with pytest.raises(LookupError):
        raw.get(historical.id)


def test_original_sqlite_schema_is_migrated_without_changing_the_project(tmp_path):
    original = SQLiteStore(tmp_path / "source.sqlite3").create("Solicitud histórica")
    path = tmp_path / "original.sqlite3"
    with connect(path) as db:
        db.execute("CREATE TABLE projects (id TEXT PRIMARY KEY, document TEXT NOT NULL)")
        db.execute("INSERT INTO projects VALUES (?, ?)", (str(original.id), original.model_dump_json()))
    migrated = SQLiteStore(path)
    assert migrated.get(original.id) == original
    admin = migrated.bootstrap_admin("admin")
    with pytest.raises(LookupError):
        migrated.get(original.id)
    administrator = migrated.for_actor(admin.actor)
    with pytest.raises(LookupError):
        administrator.get(original.id)
    migrated.assign_legacy(admin.actor, original.id, admin.actor.user_id)
    assert SQLiteStore(path).for_actor(admin.actor).get(original.id) == original
