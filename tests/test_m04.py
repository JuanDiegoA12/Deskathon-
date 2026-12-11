from dataclasses import replace
from hashlib import sha256
from uuid import UUID

import pytest

from fastapi.testclient import TestClient

from tests.test_specialized import Build, Checks, Model, Search, analysis, blueprint
from timba.api import create_app
from timba.contracts import SecurityEvidence, Stage, ValidationResult
from timba.environment import AuthorizedResource
from timba.orchestrator import Orchestrator
from timba.security import profile_for, report_for
from timba.web_runtime import ArtifactDownload, RuntimeBindings
from timba.storage import ProjectConflict, SQLiteStore


def runtime(*, external=False, resources=(), resolver=None, model=None, delivered_bytes=b""):
    profile = profile_for("script", public=external)
    observations = {
        key: SecurityEvidence(
            control_id=key, applicable=True, severity="high", result="passed",
            evidence="Observación sintética de la prueba.", limitation="Doble del runtime.",
        )
        for key in profile.required_ids
    }
    security = report_for(profile, observations, {"artifact:version-1": sha256(delivered_bytes).hexdigest()})
    return RuntimeBindings(
        model=model or Model(
            analysis(), {"queries": [{"category": "documentation", "topics": ["conciliación"]}]}, blueprint(),
        ),
        search=Search(), build=Build(),
        test=Checks(ValidationResult(passed=True, checks=["AC01: comprobado"], security=security)),
        model_is_local=not external, runners_are_local=True, runtime_id="external-test" if external else "local",
        resources=resources, public_search_topics=("conciliación",),
        artifact_resolver=resolver,
    )


def project(client, brief="Conciliación"):
    response = client.post("/projects", json={"brief": brief, "defer_start": True})
    assert response.status_code == 201
    state = response.json()
    assert not state["execution_requested"]
    return state["id"], f"/projects/{state['id']}"


def start(client, url, **options):
    return client.post(f"{url}/start", json={"public_search_topics": ["conciliación"], **options})


def test_runtime_unavailable_can_save_and_cancel_without_simulating(tmp_path):
    client = TestClient(create_app(SQLiteStore(tmp_path / "unavailable.sqlite3")))
    assert not client.get("/runtime").json()["available"]
    project_id, url = project(client)
    assert start(client, url).status_code == 503
    assert client.get(f"{url}/execution").json() is None
    assert client.get(f"{url}/delivery").status_code == 409
    assert client.get("/projects").json()[0]["id"] == project_id
    assert client.post(f"{url}/cancel").json()["stage"] == "cancelled"
    assert [event["stage"] for event in client.get(f"{url}/events").json()] == ["queued", "cancelled"]


def test_start_persists_authorization_by_uuid_and_serves_real_events(tmp_path):
    bindings = runtime(external=True)
    store = SQLiteStore(tmp_path / "projects.sqlite3")
    client = TestClient(create_app(store, runtime=bindings))
    approved, url = project(client)
    _other, other_url = project(client)
    assert start(client, url, authorize_external_model=True).status_code == 422
    assert start(client, other_url).status_code == 422
    assert not bindings.model.requests
    response = start(client, url, authorize_external_model=True, public_input_confirmed=True)
    assert response.status_code == 202 and response.json()["execution_requested"]
    assert client.get(url).json()["stage"] == "completed"
    assert client.get(f"{other_url}/execution").json() is None
    assert SQLiteStore(store.path).get_execution(UUID(approved))["authorize_external_model"] is True
    assert "execution_requested" in [entry["kind"] for entry in client.get(f"{url}/events?after=0").json()]
    assert start(client, other_url).status_code == 422


def test_runtime_rejects_out_of_scope_resources_and_sensitive_external_input(tmp_path):
    path = tmp_path / "private.csv"
    path.write_text("columna\nprivado\n")
    resource = AuthorizedResource(id="private-ledger", path=path)
    bindings = runtime(external=True, resources=(resource,))
    client = TestClient(create_app(SQLiteStore(tmp_path / "resources.sqlite3"), runtime=bindings))
    assert client.get("/runtime").json()["resources"] == [{"id": "private-ledger"}]
    assert str(path) not in client.get("/runtime").text
    _id, url = project(client, "Configurar un flujo autorizado")
    consent = {"authorize_external_model": True, "public_input_confirmed": True}
    assert start(client, url, resource_ids=["unapproved"], **consent).status_code == 422
    assert start(client, url, resource_ids=["private-ledger"], **consent).status_code == 422
    assert start(client, url, public_search_topics=["privado"], **consent).status_code == 422
    _id, private_url = project(client, "Solicitud con api_key=" + "example" * 4)
    assert start(client, private_url, **consent).status_code == 422
    assert not bindings.model.requests


def test_delivery_exposes_only_validated_refs_and_forces_attachment(tmp_path):
    calls = []
    content = b"<script>document.title='generated'</script>"

    def resolve(project_id, ref):
        calls.append((project_id, ref))
        return ArtifactDownload(filename="example.html", content=content)

    store = SQLiteStore(tmp_path / "delivery.sqlite3")
    client = TestClient(create_app(store, runtime=runtime(resolver=resolve, delivered_bytes=content)))
    project_id, url = project(client)
    assert client.get(f"{url}/artifacts/0").status_code == 409
    assert calls == []
    assert start(client, url).status_code == 202
    document = client.get(f"{url}/delivery").json()
    assert document["opening_available"] is False
    assert document["criteria"][0]["id"] == "AC01"
    assert document["checks"] == ["AC01: comprobado"]
    assert client.get(f"{url}/artifacts/1").status_code == 404
    assert client.get(f"{url}/artifacts/private.csv").status_code == 422
    assert calls == []
    item = document["artifacts"][0]
    downloaded = client.get(item["download_url"])
    assert downloaded.status_code == 200
    assert downloaded.headers["content-type"] == "application/octet-stream"
    assert downloaded.headers["content-disposition"] == 'attachment; filename="example.html"'
    assert downloaded.headers["x-content-type-options"] == "nosniff"
    assert calls == [(UUID(project_id), item["ref"])]


def test_execution_configuration_cannot_be_changed_while_resuming(tmp_path):
    store = SQLiteStore(tmp_path / "resume.sqlite3")
    state = store.create("Conciliación")
    first = store.reserve_execution(state.id, {"public_search_topics": ["conciliación"]})
    assert first.stage == Stage.QUEUED
    assert store.reserve_execution(state.id, {"public_search_topics": ["conciliación"]}) == first
    with pytest.raises(ProjectConflict):
        store.reserve_execution(state.id, {"public_search_topics": ["otro"]})
    assert [entry.kind for entry in store.events(state.id)] == ["project_created", "execution_requested"]


def test_application_serves_accessible_entry_and_packaged_assets(tmp_path):
    client = TestClient(create_app(SQLiteStore(tmp_path / "web.sqlite3")))
    document = client.get("/")
    assert document.status_code == 200
    assert 'lang="es"' in document.text
    assert "Timba" in document.text
    assert "frame-ancestors 'none'" in document.headers["content-security-policy"]
    for asset in ("/assets/app.css", "/assets/app.js"):
        assert client.get(asset).status_code == 200


def test_saved_authorization_cannot_move_to_another_runtime(tmp_path):
    bindings = runtime(external=True)
    store = SQLiteStore(tmp_path / "binding.sqlite3")
    client = TestClient(create_app(store, runtime=bindings))
    project_id, url = project(client)
    consent = {"authorize_external_model": True, "public_input_confirmed": True}
    with store.execution(UUID(project_id)) as acquired:
        assert acquired
        assert start(client, url, **consent).status_code == 202
    replacement = replace(bindings, runtime_id="replacement")
    moved = TestClient(create_app(store, runtime=replacement))
    assert start(moved, url, **consent).status_code == 409
    assert not bindings.model.requests
    assert start(client, url, **consent).status_code == 202


def test_artifact_resolver_cannot_supply_a_path_instead_of_bytes(tmp_path):
    private = tmp_path / "private.txt"
    private.write_text("contenido privado")
    bindings = runtime(resolver=lambda _project, _ref: ArtifactDownload(filename="report.txt", content=private))
    client = TestClient(create_app(SQLiteStore(tmp_path / "binding.sqlite3"), runtime=bindings))
    _, url = project(client)
    assert start(client, url).status_code == 202
    response = client.get(f"{url}/artifacts/0")
    assert response.status_code == 502
    assert "contenido privado" not in response.text


def test_direct_orchestrator_cannot_bypass_a_web_execution_reservation(tmp_path):
    bindings = runtime()
    store = SQLiteStore(tmp_path / "legacy.sqlite3")
    state = store.create("Conciliación")
    store.reserve_execution(state.id, {"runtime_id": "local", "public_search_topics": ["conciliación"]})
    from timba.web_runtime import ExecutionOptions

    agents = bindings.agents_for(state, ExecutionOptions(public_search_topics=["conciliación"]))
    with pytest.raises(ProjectConflict):
        Orchestrator(store, agents).run(state.id)
    assert not bindings.model.requests


def test_another_runtime_cannot_resolve_approved_artifact_references(tmp_path):
    calls = []

    def replacement_resolver(_project, ref):
        calls.append(ref)
        return ArtifactDownload(filename="report.txt", content=b"different runtime")

    bindings = runtime()
    store = SQLiteStore(tmp_path / "resolution.sqlite3")
    client = TestClient(create_app(store, runtime=bindings))
    _, url = project(client)
    assert start(client, url).status_code == 202

    swapped = replace(bindings, runtime_id="replacement", artifact_resolver=replacement_resolver)
    other = TestClient(create_app(store, runtime=swapped))
    assert all(not item["download_url"] for item in other.get(f"{url}/delivery").json()["artifacts"])
    assert other.get(f"{url}/artifacts/0").status_code == 503
    assert not calls


def test_project_resource_catalog_and_start_respect_uuid_scope(tmp_path):
    store = SQLiteStore(tmp_path / "scope.sqlite3")
    authorized = store.create("Conciliación autorizada")
    other = store.create("Conciliación sin autorización de recursos")
    dataset = tmp_path / "ledger.csv"
    dataset.write_text("identificador\nlocal\n")
    resource = AuthorizedResource(id="ledger", path=dataset, project_id=authorized.id)
    client = TestClient(create_app(store, runtime=runtime(resources=(resource,))))

    assert client.get("/runtime").json()["resources"] == []
    assert client.get(f"/runtime?project_id={other.id}").json()["resources"] == []
    assert client.get(f"/runtime?project_id={authorized.id}").json()["resources"] == [{"id": "ledger"}]
    assert start(client, f"/projects/{other.id}", resource_ids=["ledger"]).status_code == 422
    assert start(client, f"/projects/{authorized.id}", resource_ids=["ledger"]).status_code == 202


def test_external_model_cannot_send_detectable_credentials_back_to_runtime(tmp_path):
    model = Model(analysis(summary="Cuenta privada, token=" + "example" * 4),
                  {"queries": [{"category": "documentation", "topics": ["conciliación"]}]})
    bindings = runtime(external=True, model=model)
    client = TestClient(create_app(SQLiteStore(tmp_path / "egress.sqlite3"), runtime=bindings))
    _, url = project(client)
    assert start(client, url, authorize_external_model=True, public_input_confirmed=True).status_code == 202
    state = client.get(url).json()
    assert state["stage"] == "failed" and state["error"]["code"] == "invalid_output"
    assert len(model.requests) == 1
    assert not bindings.build.requests
