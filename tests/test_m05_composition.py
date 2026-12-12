from types import SimpleNamespace

import pytest

from timba.contracts import BuildRequest, ModelRequest, ModelResponse, RuntimeFailure, Stage, operation_id_for
from timba.m05_runtime import LocalJsonModel, ProjectOpenCode, create_runtime
from timba.storage import SQLiteStore


def test_json_model_uses_local_structured_call_and_returns_public_dto():
    calls = []

    class Router:
        ollama = SimpleNamespace(context_tokens=4096)

        def generate(self, request):
            calls.append(request)
            return SimpleNamespace(text="{}", model="qwen3:1.7b", provider="ollama")

    from uuid import uuid4

    output = LocalJsonModel(Router()).generate(
        ModelRequest(operation_id=uuid4(), prompt="Dato sintético", timeout_seconds=180),
    )
    assert type(output) is ModelResponse
    assert calls[0].response_format == "json" and not calls[0].external_allowed
    assert calls[0].sensitivity == "sensitive"
    assert calls[0].timeout_seconds == 180


def test_opencode_requires_current_project_and_persisted_public_consent(tmp_path):
    store = SQLiteStore(tmp_path / "projects.sqlite3")
    state = store.create("Necesidad sintética")
    runner = SimpleNamespace(build=lambda *args, **kwargs: (args, kwargs))
    gate = ProjectOpenCode(runner, store, "local-m05")
    request = BuildRequest(project_id=state.id, operation_id=operation_id_for(state.id, Stage.BUILDING, 0),
                           specification={})
    with pytest.raises(RuntimeFailure):
        gate.build(request)
    store.reserve_execution(state.id, {"runtime_id": "local-m05", "public_input_confirmed": True,
                                      "authorize_external_runners": True})
    store.transition(store.get(state.id), Stage.BUILDING, "stage_started")
    _, passed = gate.build(request)
    assert passed["options"].public and passed["options"].external_allowed
    with pytest.raises(RuntimeFailure):
        ProjectOpenCode(runner, store, "otro").build(request)


def test_factory_fails_closed_without_trusted_deployment(monkeypatch):
    monkeypatch.delenv("TIMBA_M05_DEPLOYMENT", raising=False)
    with pytest.raises(ValueError, match="TIMBA_M05_DEPLOYMENT"):
        create_runtime()


def test_factory_wires_all_ports_and_rejects_missing_sandbox_limits(tmp_path, monkeypatch):
    from timba import m05_runtime
    from timba.m05_criteria import CriterionProbe, ProbeCase
    from timba.web_runtime import RuntimeAvailabilityError, RuntimeBindings

    ready = SimpleNamespace(rootless=True, limits_available=False, context="rootless")

    class Sandbox:
        def __init__(self, root, *, image):
            assert root == tmp_path and image.startswith("sha256:")

        def status(self):
            return ready

        def _check_image(self, context, timeout, cancel):
            assert context == "rootless"

    search_requests = []

    class Search:
        def __init__(self, endpoint, *, allow_local):
            assert endpoint == "http://127.0.0.1:8888/search" and allow_local

        def search(self, request):
            search_requests.append(request)
            assert request.query == "SearXNG"
            assert request.timeout_seconds == 5

    deployment = m05_runtime.TrustedDeployment(
        isolated_execute=lambda *args: pytest.fail("No OpenCode on factory initialization"),
        free_model_check=lambda model: False,
        probes=(CriterionProbe(
            criterion_id="SALIDA_JSON", description="Salida exacta", verification="Caso aprobado",
            cases=(ProbeCase(name="caso", entrypoint="app.py"),),
        ),),
    )
    monkeypatch.setattr(m05_runtime, "_deployment", lambda: deployment)
    monkeypatch.setattr(m05_runtime, "DockerSandbox", Sandbox)
    monkeypatch.setattr(m05_runtime, "SearxngSearchProvider", Search)
    monkeypatch.setattr(m05_runtime.ModelRouter, "from_env",
                        lambda: SimpleNamespace(ollama=SimpleNamespace(available=lambda: True)))
    monkeypatch.setenv("TIMBA_M05_RUNTIME_ID", "local-m05")
    monkeypatch.setenv("TIMBA_M05_PUBLIC_TOPICS", "conciliación ATS")
    monkeypatch.setenv("TIMBA_M05_SEARCH_ENDPOINT", "http://127.0.0.1:8888/search")
    monkeypatch.setenv("TIMBA_M05_SEARCH_LOOPBACK", "true")
    monkeypatch.setenv("TIMBA_M05_ARTIFACT_ROOT", str(tmp_path))
    monkeypatch.setenv("TIMBA_M05_DOCKER_IMAGE", "sha256:" + "a" * 64)
    monkeypatch.setenv("TIMBA_DB", str(tmp_path / "state.sqlite3"))

    with pytest.raises(RuntimeAvailabilityError, match="rootless"):
        create_runtime()
    ready.limits_available = True
    runtime = create_runtime()
    assert isinstance(runtime, RuntimeBindings)
    assert runtime.model_is_local and not runtime.runners_are_local
    assert runtime.artifact_resolver is not None
    assert runtime.build.coverage_check == runtime.test.coverage_issues
    assert runtime.design_coverage.__self__ is runtime.test
    (authorized_criterion,) = runtime.acceptance_catalog["cli"]
    assert authorized_criterion.id == "SALIDA_JSON"
    assert "cases" not in authorized_criterion.model_dump()
    assert runtime.inference_timeouts.model_dump() == {"analyst": 60, "researcher": 60, "architect": 180}
    monkeypatch.setenv("TIMBA_M05_ARCHITECT_TIMEOUT_SECONDS", "240")
    assert create_runtime().inference_timeouts.architect == 240
    monkeypatch.setenv("TIMBA_M05_ARCHITECT_TIMEOUT_SECONDS", "3601")
    with pytest.raises(RuntimeAvailabilityError) as exc:
        create_runtime()
    assert exc.value.code == "configuration_invalid"
    monkeypatch.delenv("TIMBA_M05_ARCHITECT_TIMEOUT_SECONDS")
    monkeypatch.setenv("TIMBA_M05_PUBLIC_TOPICS", "contacto fixture@example.invalid")
    with pytest.raises(ValueError, match="datos no públicos"):
        create_runtime()
    assert len(search_requests) == 2

    def search_unavailable(self, request):
        raise OSError("detalle interno")

    monkeypatch.setenv("TIMBA_M05_PUBLIC_TOPICS", "conciliación ATS")
    monkeypatch.setattr(Search, "search", search_unavailable)
    with pytest.raises(RuntimeAvailabilityError) as exc:
        create_runtime()
    assert exc.value.code == "search_unavailable"
    assert "detalle interno" not in str(exc.value)


def test_opencode_receives_cancellation_signal_from_sqlite(tmp_path):
    store = SQLiteStore(tmp_path / "state.sqlite3")
    state = store.create("Necesidad")
    store.reserve_execution(state.id, {"runtime_id": "r", "public_input_confirmed": True,
                                      "authorize_external_runners": True})
    store.transition(store.get(state.id), Stage.BUILDING, "stage_started")
    request = BuildRequest(project_id=state.id, operation_id=operation_id_for(state.id, Stage.BUILDING, 0),
                           specification={})

    def build(request, *, options, cancel):
        store.cancel(request.project_id)
        assert cancel.wait(2)

    ProjectOpenCode(SimpleNamespace(build=build), store, "r").build(request)
    assert store.get(state.id).stage == Stage.CANCELLED


def test_json_model_respects_real_ollama_adapter_output_limit():
    from uuid import uuid4
    from timba.runtime.models import ModelRouter, Ollama

    def request(method, url, **kwargs):
        assert kwargs["payload"]["format"] == "json"
        assert kwargs["payload"]["options"]["num_predict"] == 512
        assert url == "http://127.0.0.1:11434/api/chat"
        return {"message": {"content": "{}"}}

    router = ModelRouter(Ollama(request=request, context_tokens=1024))
    assert LocalJsonModel(router).generate(ModelRequest(operation_id=uuid4(), prompt="Sintético")).text == "{}"


@pytest.mark.parametrize(("format", "ids", "missing"), [
    ("web_app", ("AC01",), ("AC01",)),
    ("cli", ("OTHER",), ("OTHER", "AC01")),
    ("cli", ("AC01",), ("AC02",)),
    ("cli", ("ac01", "AC02"), ()),
])
def test_opencode_checks_coverage_against_the_persisted_blueprint(tmp_path, format, ids, missing):
    from timba.contracts import AgentResult, AgentRole, ErrorCode
    from timba.m05_criteria import CriterionProbe, CriterionTestRunner, ProbeCase
    from timba.specialized import Blueprint

    store = SQLiteStore(tmp_path / "projects.sqlite3")
    project = store.create("Necesidad sintética")
    store.reserve_execution(project.id, {
        "runtime_id": "local-m05", "public_input_confirmed": True, "authorize_external_runners": True,
    })
    blueprint = Blueprint(
        format=format, approach="build", summary="Ejercicio", deliverables=["Programa"],
        acceptance_criteria=[{"id": key, "description": "Requisito", "verification": "Verificar"} for key in ids],
    ).model_dump(mode="json")
    store.transition(store.get(project.id), Stage.BUILDING, "stage_started", changes={
        "results": {AgentRole.ARCHITECT: AgentResult(
            operation_id=operation_id_for(project.id, Stage.DESIGNING, 0),
            role=AgentRole.ARCHITECT, ok=True, outputs=blueprint,
        )},
    })
    probes = tuple(
        CriterionProbe(criterion_id=key, description="Requisito", verification="Verificar",
                       cases=(ProbeCase(name="caso", entrypoint="app.py"),))
        for key in ("AC01", "AC02")
    )
    verifier = CriterionTestRunner(None, None, None, store, probes=probes)
    calls = []
    runner = SimpleNamespace(build=lambda *args, **kwargs: calls.append(args))
    gate = ProjectOpenCode(runner, store, "local-m05", coverage_check=verifier.coverage_issues)
    request = BuildRequest(project_id=project.id, operation_id=operation_id_for(project.id, Stage.BUILDING, 0),
                           specification={"blueprint": blueprint})
    if missing:
        with pytest.raises(RuntimeFailure) as err:
            gate.build(request)
        assert err.value.failure.code == ErrorCode.VALIDATION_FAILED
        assert all(f"{key}:" in err.value.failure.message for key in missing)
        assert not calls
    else:
        gate.build(request)
        assert calls == [(request,)]
        other = request.model_copy(update={"specification": {
            "blueprint": {**blueprint, "summary": "Diseño distinto al registrado"},
        }})
        with pytest.raises(RuntimeFailure) as err:
            gate.build(other)
        assert err.value.failure.code == ErrorCode.INVALID_INPUT
        assert calls == [(request,)]
