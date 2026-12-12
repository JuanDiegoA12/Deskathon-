import json
from uuid import uuid4, uuid5

import pytest

from tests.test_juan_local_builder import DIGEST
from timba.contracts import BuildRequest, BuildRunner, ErrorCode, RuntimeFailure, TestRequest as ValidationRequest
from timba.runtime.artifacts import ArtifactStore
from timba.runtime.local_builder import OllamaBuildRunner
from timba.runtime.models import HttpError, Ollama
from timba.runtime.validation import Validator, _static_checks

SOURCE = "def duplicar(valor):\n    return valor * 2\n"
TEST = "from calcular import duplicar\n\ndef test_duplicar():\n    assert duplicar(3) == 6\n"
TRUNCATED = object()


def specification(deliverables):
    return {
        "blueprint": {"format": "cli", "summary": "Calcula el doble de un valor.",
                      "deliverables": deliverables,
                      "acceptance_criteria": [{"id": "CHECK", "description": "duplica",
                                               "verification": "Verifica duplicar(3)."}]},
        "user_requirements": {"requirements": ["Crear una CLI", "Incluir README y timba.json"]},
    }


def build_request(*, project_id=None, deliverables=None, **kwargs):
    return BuildRequest(
        operation_id=uuid4(), project_id=project_id or uuid4(),
        specification=specification(deliverables or ["calcular.py", "pruebas", "README", "timba.json"]),
        **kwargs,
    )


def transport_for(*responses):
    responses = iter(responses)
    packets = []

    def transport(method, url, *, timeout, headers=None, payload=None):
        if method == "GET":
            return {"models": [{"name": "qwen3:1.7b", "digest": DIGEST}]}
        packets.append(payload)
        value = next(responses)
        if isinstance(value, Exception):
            raise value
        if value is TRUNCATED:
            return {"done": True, "done_reason": "length", "prompt_eval_count": 90,
                    "eval_count": payload["options"]["num_predict"], "message": {"content": "fragmento-incompleto"}}
        return {"done": True, "done_reason": "stop", "prompt_eval_count": 90, "eval_count": 30,
                "message": {"content": json.dumps(value if isinstance(value, dict) else {"content": value})}}

    return transport, packets


def test_modular_build_assembles_a_buildrunner_package(tmp_path):
    store = ArtifactStore(tmp_path)
    transport, packets = transport_for(SOURCE, TEST)
    runner = OllamaBuildRunner(store, Ollama(request=transport), modular=True)
    assert isinstance(runner, BuildRunner)
    request = build_request()
    ref, = runner.build(request).artifact_refs
    workspace = store.resolve(request.project_id, ref)
    manifest, problems = _static_checks(workspace)
    assert not problems
    assert manifest.entrypoint == "calcular.py" and manifest.tests == ["tests/test_calcular.py"]
    assert manifest.dependencies == [] and manifest.readme == "README.md"
    assert (workspace / "calcular.py").read_text() == SOURCE
    assert (workspace / manifest.tests[0]).read_text() == TEST
    assert "python calcular.py" in (workspace / manifest.readme).read_text()
    assert runner.report(request.project_id, ref).completion_tokens == 60
    assert len(packets) == 2
    first, second = (json.loads(p["messages"][1]["content"]) for p in packets)
    assert first["file"] == "calcular.py" and second["file"] == "tests/test_calcular.py"
    assert "timba.json" not in packets[0]["messages"][1]["content"]
    assert SOURCE not in packets[1]["messages"][1]["content"]
    assert "duplicar(valor)" in packets[1]["messages"][1]["content"]
    assert all(set(p["format"]["properties"]) == {"content"} for p in packets)

    class RecordingSandbox:
        def run(self, workspace_path, args, timeout):
            from timba.runtime.process import ProcessResult

            assert workspace_path == workspace and args[:3] == ["python", "-I", "-c"]
            assert args[-1] == "./tests/test_calcular.py"
            return ProcessResult(0, 'TIMBA_JUNIT:<testsuites><testsuite tests="1" failures="0" errors="0" skipped="0"/></testsuites>', "")

    sandbox = RecordingSandbox()
    outcome = Validator(store, sandbox).test(ValidationRequest(
        operation_id=uuid4(), project_id=request.project_id, artifact_refs=[ref],
    ))
    assert outcome.passed


@pytest.mark.parametrize("bad", [
    "...\n", "pass", "def main():\n    ...", {"path": "timba.json", "content": SOURCE},
    {"path": "../otro.py", "content": SOURCE}, "def label():\n    return 'é' * 1\n" + "#" * 17000,
])
def test_invalid_first_file_stops_without_a_second_call(tmp_path, bad):
    store = ArtifactStore(tmp_path)
    transport, packets = transport_for(bad)
    runner = OllamaBuildRunner(store, Ollama(request=transport), modular=True)
    with pytest.raises(RuntimeFailure) as error:
        runner.build(build_request())
    assert error.value.failure.code == ErrorCode.INVALID_OUTPUT
    assert len(packets) == 1 and not list(tmp_path.iterdir())


@pytest.mark.parametrize("declared", ["../calcular.py", "/calcular.py", "tests/test/../test_calcular.py",
                                      "opencode.json", "agents.md", "sub/timba.json", "otro.py"])
def test_modular_plan_rejects_unsafe_or_unsupported_layout_before_post(tmp_path, declared):
    transport, packets = transport_for()
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), Ollama(request=transport), modular=True)
    with pytest.raises(RuntimeFailure) as error:
        runner.build(build_request(deliverables=["calcular.py", declared]))
    assert error.value.failure.code == ErrorCode.INVALID_INPUT
    assert not packets and not list(tmp_path.iterdir())


@pytest.mark.parametrize("bad", ["...", "def test_trivial():\n    assert True", HttpError(503),
                               "def test_unrelated():\n    assert duplicar(3) == 6"])
def test_failed_or_missing_tests_leave_no_partial_package(tmp_path, bad):
    transport, packets = transport_for(SOURCE, bad)
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), Ollama(request=transport), modular=True)
    with pytest.raises(RuntimeFailure):
        runner.build(build_request())
    assert len(packets) == 2 and not list(tmp_path.iterdir())


def test_real_python_ellipsis_expression_is_preserved(tmp_path):
    transport, _ = transport_for("def duplicar(valor):\n    return str(valor[...])\n", TEST)
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), Ollama(request=transport), modular=True)
    assert runner.build(build_request()).artifact_refs


def test_modular_repair_regenerates_only_the_file_identified_by_trusted_diagnostics(tmp_path):
    transport, packets = transport_for(SOURCE, TEST, SOURCE.replace(" * 2", " + valor"))
    store = ArtifactStore(tmp_path)
    runner = OllamaBuildRunner(store, Ollama(request=transport), modular=True)
    initial = build_request()
    ref, = runner.build(initial).artifact_refs
    request = build_request(project_id=initial.project_id, previous_artifacts=[ref])
    request = request.model_copy(update={
        "specification": {**request.specification, "repair": {"attempt": 1, "checks": [
            "CHECK: el caso de aceptación no produjo el resultado esperado.",
        ]}},
    })
    repaired, = runner.build(request).artifact_refs
    assert len(packets) == 3 and json.loads(packets[-1]["messages"][1]["content"])["file"] == "calcular.py"
    old, new = (store.resolve(initial.project_id, item) for item in (ref, repaired))
    assert (new / "calcular.py").read_text() != (old / "calcular.py").read_text()
    for path in ("tests/test_calcular.py", "README.md", "timba.json"):
        assert (new / path).read_bytes() == (old / path).read_bytes()


def test_modular_repair_without_an_identified_file_spends_no_inference(tmp_path):
    transport, packets = transport_for(SOURCE, TEST)
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), Ollama(request=transport), modular=True)
    initial = build_request()
    ref, = runner.build(initial).artifact_refs
    request = build_request(project_id=initial.project_id, previous_artifacts=[ref])
    request = request.model_copy(update={
        "specification": {**request.specification, "repair": {"attempt": 1, "checks": ["Fallaron las pruebas."]}},
    })
    with pytest.raises(RuntimeFailure, match="único componente"):
        runner.build(request)
    assert len(packets) == 2


def test_modular_call_rejects_input_without_context_headroom_before_inference(tmp_path):
    transport, packets = transport_for()
    provider = Ollama(request=transport, context_tokens=1024)
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), provider, modular=True)
    with pytest.raises(RuntimeFailure, match="límites locales"):
        runner.build(build_request())
    assert packets == [] and not list(tmp_path.iterdir())


def test_syntax_repair_regenerates_only_the_file_and_accounts_for_all_calls(tmp_path, monkeypatch):
    from timba.runtime.models import Provider

    transport, packets = transport_for("def duplicar(valor:\n", SOURCE, TEST)
    provider = Ollama(request=transport)
    calls = []
    generate = Provider.generate_until

    def record(call, deadline):
        calls.append((call, deadline))
        return generate(provider, call, deadline)

    monkeypatch.setattr(provider, "generate_until", record)
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), provider, modular=True)
    request = build_request()
    ref, = runner.build(request).artifact_refs

    first, repair, tests = [json.loads(packet["messages"][1]["content"]) for packet in packets]
    assert first["file"] == repair["file"] == "calcular.py"
    assert repair["syntax_repair"]["diagnostic"]["line"] == 1
    assert repair["syntax_repair"]["content"] == "def duplicar(valor:\n"
    assert tests["file"] == "tests/test_calcular.py"
    assert "syntax_repair" not in tests
    assert [call.operation_id for call, _ in calls] == [
        uuid5(request.operation_id, "calcular.py"),
        uuid5(request.operation_id, "calcular.py:syntax-repair"),
        uuid5(request.operation_id, "tests/test_calcular.py"),
    ]
    assert calls[0][1] == calls[1][1] == calls[2][1]
    assert [call.max_tokens for call, _ in calls] == [1024, 1024, 1024]
    assert runner.report(request.project_id, ref).completion_tokens == 90


@pytest.mark.parametrize(("responses", "expected_calls", "diagnostic"), [
    (("def incompleto(\n", "def aún_incompleto(\n"), 2, "sintaxis"),
    (("def incompleto(\n", SOURCE, "def test_incompleto(\n"), 3, "sintaxis"),
    ((SOURCE, "def test_incompleto(\n", "def test_peor(\n"), 3, "sintaxis"),
    (("def incompleto(\n", "import forbidden_package\n" + SOURCE), 2, "dependencias"),
    (("def incompleto(\n", "return 2\n"), 2, "sintaxis"),
])
def test_syntax_repair_is_bounded_and_failed_files_never_publish(tmp_path, responses, expected_calls, diagnostic):
    transport, packets = transport_for(*responses)
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), Ollama(request=transport), modular=True)
    with pytest.raises(RuntimeFailure, match=diagnostic) as error:
        runner.build(build_request())
    assert error.value.failure.code == ErrorCode.INVALID_OUTPUT
    assert len(packets) == expected_calls
    assert not list(tmp_path.iterdir())


def test_syntax_repair_never_sends_a_rejected_credential_back(tmp_path):
    transport, packets = transport_for('password="sintetico_y_privado"\ndef incompleto(\n')
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), Ollama(request=transport), modular=True)
    with pytest.raises(RuntimeFailure, match="dato prohibido"):
        runner.build(build_request())
    assert len(packets) == 1
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(("responses", "paths", "limits"), [
    ((TRUNCATED, SOURCE, TEST), ["calcular.py", "calcular.py", "tests/test_calcular.py"], [2048, 3072, 1024]),
    ((SOURCE, TRUNCATED, TEST), ["calcular.py", "tests/test_calcular.py", "tests/test_calcular.py"], [2048, 1024, 2048]),
])
def test_modular_recovers_a_truncated_file_without_reusing_partial_output(tmp_path, responses, paths, limits):
    transport, packets = transport_for(*responses)
    provider = Ollama(request=transport, context_tokens=8192, development_max_tokens=3072)
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), provider, modular=True, initial_source_tokens=2048)
    request = build_request()
    ref, = runner.build(request).artifact_refs
    assert [json.loads(packet["messages"][-1]["content"])["file"] for packet in packets] == paths
    assert [packet["options"]["num_predict"] for packet in packets] == limits
    assert not any("fragmento-incompleto" in json.dumps(packet) for packet in packets)
    assert runner.report(request.project_id, ref).completion_tokens == limits[responses.index(TRUNCATED)] + 60


def test_second_token_limit_reports_the_file_and_never_publishes(tmp_path):
    transport, packets = transport_for(SOURCE, TRUNCATED, TRUNCATED)
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), Ollama(request=transport), modular=True)
    with pytest.raises(RuntimeFailure, match=r"tests/test_calcular.py.*límite de tokens"):
        runner.build(build_request())
    assert len(packets) == 3
    assert not list(tmp_path.iterdir())


def test_resume_replays_truncation_metadata_without_sending_the_same_call_twice(tmp_path, monkeypatch):
    from timba.contracts import Stage
    from timba.storage import SQLiteStore

    projects = SQLiteStore(tmp_path / "projects.sqlite3")
    project = projects.transition(projects.create("Proyecto CLI"), Stage.BUILDING, "fixture")
    root = tmp_path / "artifacts"
    root.mkdir()
    store = ArtifactStore(root)
    transport, packets = transport_for(TRUNCATED)
    provider = Ollama(request=transport, context_tokens=8192, development_max_tokens=3072)
    runner = OllamaBuildRunner(store, provider, modular=True, project_store=projects, initial_source_tokens=2048)
    request = build_request(project_id=project.id)
    ask = runner._ask_for_file

    def stop_before_recovery(*args, **kwargs):
        if kwargs.get("recovery") == "token-limit":
            raise InterruptedError
        return ask(*args, **kwargs)

    monkeypatch.setattr(runner, "_ask_for_file", stop_before_recovery)
    with pytest.raises(InterruptedError):
        runner.build(request)
    assert len(packets) == 1 and not list(root.iterdir())

    transport, packets = transport_for(SOURCE, TEST)
    provider = Ollama(request=transport, context_tokens=8192, development_max_tokens=3072)
    reopened = OllamaBuildRunner(store, provider, modular=True, project_store=SQLiteStore(projects.path),
                                 initial_source_tokens=2048)
    ref, = reopened.build(request).artifact_refs
    assert [packet["options"]["num_predict"] for packet in packets] == [3072, 1024]
    assert reopened.report(project.id, ref).completion_tokens == 2108


def test_modular_runner_preserves_existing_custom_source_limit(tmp_path):
    transport, packets = transport_for(SOURCE, TEST)
    provider = Ollama(request=transport, context_tokens=8192, development_max_tokens=3072)
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), provider, modular=True)
    assert runner.build(build_request()).artifact_refs
    assert [packet["options"]["num_predict"] for packet in packets] == [3072, 1024]


@pytest.mark.parametrize("declared_encoding", ["no-such-encoding", "latin-1"])
def test_modular_compiles_the_same_utf8_bytes_published_for_validation(tmp_path, declared_encoding):
    invalid = f"# coding: {declared_encoding}\n{SOURCE}"
    transport, packets = transport_for(invalid, SOURCE, TEST)
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), Ollama(request=transport), modular=True)
    assert runner.build(build_request()).artifact_refs
    prompts = [json.loads(packet["messages"][-1]["content"]) for packet in packets]
    assert [prompt["file"] for prompt in prompts] == ["calcular.py", "calcular.py", "tests/test_calcular.py"]
    assert "syntax_repair" in prompts[1]


@pytest.mark.parametrize(("failed_call", "code", "diagnostic"), [
    (HttpError(503), ErrorCode.UNAVAILABLE, "no está disponible"),
    (TRUNCATED, ErrorCode.EXECUTION_FAILED, r"calcular.py.*límite de tokens.*Presupuesto"),
])
def test_global_budget_survives_new_runner_and_counts_a_failed_call(tmp_path, failed_call, code, diagnostic):
    from timba.contracts import Stage, operation_id_for
    from timba.storage import SQLiteStore

    projects = SQLiteStore(tmp_path / "projects.sqlite3")
    project = projects.create("Calcular dos veces un valor")
    project = projects.transition(project, Stage.BUILDING, "fixture")
    root = tmp_path / "artifacts"
    root.mkdir()
    store = ArtifactStore(root)

    transport, packets = transport_for(SOURCE, TEST, failed_call)
    runner = OllamaBuildRunner(store, Ollama(request=transport), modular=True, project_store=projects)
    initial = build_request(project_id=project.id).model_copy(update={
        "operation_id": operation_id_for(project.id, Stage.BUILDING, 0),
    })
    ref, = runner.build(initial).artifact_refs
    project = projects.transition(project, Stage.REPAIRING, "fixture", changes={"repairs": 1})
    repair = build_request(project_id=project.id, previous_artifacts=[ref])
    repair = repair.model_copy(update={
        "operation_id": operation_id_for(project.id, Stage.REPAIRING, 1),
        "specification": {**repair.specification, "repair": {"attempt": 1, "checks": ["CHECK: el caso falló."]}},
    })
    with pytest.raises(RuntimeFailure, match=diagnostic) as upstream:
        runner.build(repair)
    assert upstream.value.failure.code == code
    assert len(packets) == 3

    transport, packets = transport_for()
    reopened = OllamaBuildRunner(store, Ollama(request=transport), modular=True,
                               project_store=SQLiteStore(projects.path))
    with pytest.raises(RuntimeFailure, match="Presupuesto"):
        reopened.build(repair.model_copy(update={"operation_id": uuid4()}))
    assert not packets
    assert {path.name for path in (root / str(project.id)).iterdir()} == {ref, f".ollama-{ref}.json"}


def test_resume_reuses_private_file_response_without_another_inference(tmp_path, monkeypatch):
    from timba.contracts import Stage
    from timba.storage import SQLiteStore

    projects = SQLiteStore(tmp_path / "projects.sqlite3")
    project = projects.transition(projects.create("Proyecto CLI"), Stage.BUILDING, "fixture")
    root = tmp_path / "artifacts"
    root.mkdir()
    store = ArtifactStore(root)
    transport, packets = transport_for(SOURCE)
    runner = OllamaBuildRunner(store, Ollama(request=transport), modular=True, project_store=projects)
    request = build_request(project_id=project.id)

    def stop_before_tests(*_args, **_kwargs):
        raise InterruptedError

    monkeypatch.setattr("timba.runtime.local_builder._interface", stop_before_tests)
    with pytest.raises(InterruptedError):
        runner.build(request)
    assert len(packets) == 1 and not list(root.iterdir())
    monkeypatch.undo()

    transport, packets = transport_for(TEST)
    runner = OllamaBuildRunner(store, Ollama(request=transport), modular=True,
                               project_store=SQLiteStore(projects.path))
    ref, = runner.build(request).artifact_refs
    assert len(packets) == 1 and json.loads(packets[0]["messages"][1]["content"])["file"] == "tests/test_calcular.py"
    assert runner.report(project.id, ref).completion_tokens == 60


def test_resume_accepts_an_integral_receipt_from_before_fase6(tmp_path):
    from timba.contracts import Stage
    from timba.storage import SQLiteStore

    root = tmp_path / "artifacts"
    root.mkdir()
    store = ArtifactStore(root)
    projects = SQLiteStore(tmp_path / "projects.sqlite3")
    project = projects.transition(projects.create("Proyecto CLI"), Stage.BUILDING, "fixture")
    request = build_request(project_id=project.id)
    transport, _ = transport_for(SOURCE, TEST)
    previous = OllamaBuildRunner(store, Ollama(request=transport), modular=True).build(request)
    transport, packets = transport_for()
    reopened = OllamaBuildRunner(store, Ollama(request=transport), modular=True, project_store=projects)
    assert reopened.build(request.model_copy(update={"timeout_seconds": 1800.0})) == previous
    assert not packets


def test_global_deadline_expires_after_reopening_sqlite(tmp_path, monkeypatch):
    from timba.contracts import Stage
    from timba.storage import SQLiteStore

    projects = SQLiteStore(tmp_path / "projects.sqlite3")
    project = projects.transition(projects.create("Proyecto CLI"), Stage.BUILDING, "fixture")
    monkeypatch.setattr("timba.storage.time", lambda: 1000.0)
    expiry, _ = projects.reserve_local_inference(project.id, uuid4(), "fingerprint", 3, 1800)
    assert expiry == 2800.0
    monkeypatch.setattr("timba.storage.time", lambda: 2800.0)
    with pytest.raises(RuntimeFailure, match="Plazo global") as error:
        SQLiteStore(projects.path).reserve_local_inference(project.id, uuid4(), "fingerprint", 3, 1800)
    assert error.value.failure.code == ErrorCode.TIMEOUT
