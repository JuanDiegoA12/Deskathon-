import json
from uuid import uuid4

import pytest

from tests.test_juan_local_builder import DIGEST
from timba.contracts import BuildRequest, BuildRunner, ErrorCode, RuntimeFailure, TestRequest as ValidationRequest
from timba.runtime.artifacts import ArtifactStore
from timba.runtime.local_builder import OllamaBuildRunner
from timba.runtime.models import HttpError, Ollama
from timba.runtime.validation import Validator, _static_checks

SOURCE = "def duplicar(valor):\n    return valor * 2\n"
TEST = "from calcular import duplicar\n\ndef test_duplicar():\n    assert duplicar(3) == 6\n"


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
    "...\n", "`...`", "pass", "def main():\n    ...", "code(", {"path": "timba.json", "content": SOURCE},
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
