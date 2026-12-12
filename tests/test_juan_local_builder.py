import json
from uuid import uuid4

import pytest

from timba.contracts import BuildRequest, BuildResponse, BuildRunner, ErrorCode, RuntimeFailure
from timba.runtime.artifacts import ArtifactStore
from timba.runtime.models import Ollama

DIGEST = "8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7"


def package():
    return {
        "manifest": {"entrypoint": "app.py", "readme": "README.md",
                     "tests": ["test_app.py"], "dependencies": []},
        "files": [
            {"path": "app.py", "content": "def label():\n    return 'fixture'\n"},
            {"path": "test_app.py", "content": "from app import label\n\ndef test_label():\n    assert label() == 'fixture'\n"},
            {"path": "README.md", "content": "Ejecuta pytest.\n"},
        ],
    }


def transport_for(content, *, digest=DIGEST, model="qwen3:1.7b", **extra):
    calls = []

    def transport(method, url, *, timeout, headers=None, payload=None):
        calls.append((method, url, timeout, headers, payload))
        if url.endswith("/api/tags"):
            return {"models": [{"name": model, "digest": digest}]}
        if isinstance(content, Exception):
            raise content
        return {
            "model": model, "done": True, "done_reason": "stop",
            "message": {"content": content if isinstance(content, str) else json.dumps(content)},
            "prompt_eval_count": 35, "eval_count": 20, "total_duration": 1_900_000_000,
            **extra,
        }

    return transport, calls


def make_request(**kwargs):
    fields = {"operation_id": uuid4(), "project_id": uuid4(),
              "specification": {"goal": "Módulo Python de demostración"}, "timeout_seconds": 45}
    return BuildRequest.model_validate({**fields, **kwargs})


def test_buildrunner_publishes_model_files_and_records_persistent_provenance(tmp_path):
    from timba.runtime.local_builder import OllamaBuildRunner

    transport, calls = transport_for(package())
    store = ArtifactStore(tmp_path)
    runner = OllamaBuildRunner(store, Ollama(request=transport))
    request = make_request()
    assert isinstance(runner, BuildRunner)
    result = runner.build(request)
    assert BuildResponse.model_validate_json(result.model_dump_json()) == result
    ref, = result.artifact_refs
    workspace = store.resolve(request.project_id, ref)
    assert (workspace / "app.py").read_text() == package()["files"][0]["content"]
    assert json.loads((workspace / "timba.json").read_text()) == package()["manifest"]
    assert {path.name for path in workspace.iterdir()} == {"app.py", "test_app.py", "README.md", "timba.json"}
    assert [url for _, url, _, _, _ in calls] == [
        "http://127.0.0.1:11434/api/tags", "http://127.0.0.1:11434/api/chat",
    ]
    _, _, timeout, headers, payload = calls[-1]
    assert 0 < timeout <= 45 and headers is None
    assert payload["format"]["type"] == "object"
    assert payload["options"]["num_predict"] <= 1024 and "tools" not in payload
    assert all(item["role"] in {"system", "user"} for item in payload["messages"])
    reopened = OllamaBuildRunner(store, Ollama(request=lambda *args, **kw: pytest.fail("already generated")))
    assert reopened.build(request) == result
    report = reopened.report(request.project_id, ref)
    assert (report.engine, report.model, report.prompt_tokens, report.completion_tokens) == ("ollama", "qwen3:1.7b", 35, 20)
    assert report.backend_seconds == 1.9 and report.generation_seconds >= 0
    with pytest.raises(RuntimeFailure) as conflict:
        reopened.build(request.model_copy(update={"specification": {"goal": "otra entrada"}}))
    assert conflict.value.failure.code == ErrorCode.INVALID_INPUT


@pytest.mark.parametrize("path", ["../escapa.py", "/abs.py", "C:\\archivo.py", "sub/../escapa.py",
                                  "sub//app.py", "timba.json", "opencode.json", ".env", "app.sh"])
def test_model_paths_cannot_escape_or_write_reserved_files(tmp_path, path):
    from timba.runtime.local_builder import OllamaBuildRunner

    value = package()
    value["files"].append({"path": path, "content": "efecto"})
    request = make_request()
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), Ollama(request=transport_for(value)[0]))
    with pytest.raises(RuntimeFailure) as error:
        runner.build(request)
    assert error.value.failure.code == ErrorCode.INVALID_OUTPUT
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("damage", ["extra", "large_file", "too_many", "missing", "duplicate", "private", "ambiguous", "manifest_credential", "total"])
def test_invalid_output_never_publishes_a_candidate(tmp_path, damage):
    from timba.runtime.local_builder import OllamaBuildRunner

    value = package()
    if damage == "extra":
        value["other"] = True
    elif damage == "large_file":
        value["files"][0]["content"] = "x" * 16385
    elif damage == "too_many":
        value["files"].extend({"path": f"file{i}.py", "content": "pass"} for i in range(8))
    elif damage == "missing":
        value["files"].pop(1)
    elif damage == "duplicate":
        value["files"].append({"path": "APP.py", "content": "pass"})
    elif damage == "private":
        value["files"][0]["content"] = 'password="sintetico_y_privado"'
    elif damage == "manifest_credential":
        value["manifest"]["dependencies"] = ["password=valor_sintetico"]
    elif damage == "total":
        value["files"].extend({"path": f"extra{i}.py", "content": "x" * 12000} for i in range(3))
    elif damage == "ambiguous":
        value = '{"manifest":{},' + json.dumps(value)[1:]
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), Ollama(request=transport_for(value)[0]))
    with pytest.raises(RuntimeFailure) as error:
        runner.build(make_request())
    assert error.value.failure.code == ErrorCode.INVALID_OUTPUT
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("content,overrides,outcome", [
    (TimeoutError(), {}, ErrorCode.TIMEOUT),
    (OSError(), {}, ErrorCode.UNAVAILABLE),
    ("not json", {}, ErrorCode.INVALID_OUTPUT),
    ("{}", {"done_reason": "length"}, ErrorCode.INVALID_OUTPUT),
])
def test_inference_failure_is_structured_and_never_retried(tmp_path, content, overrides, outcome):
    from timba.runtime.local_builder import OllamaBuildRunner

    transport, calls = transport_for(content, **overrides)
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), Ollama(request=transport))
    with pytest.raises(RuntimeFailure) as error:
        runner.build(make_request())
    assert error.value.failure.code == outcome
    assert [method for method, *_ in calls] == ["GET", "POST"]
    assert not list(tmp_path.iterdir())


def test_unapproved_model_digest_blocks_chat(tmp_path):
    from timba.runtime.local_builder import OllamaBuildRunner

    transport, calls = transport_for(package(), digest="0" * 64)
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), Ollama(request=transport))
    with pytest.raises(RuntimeFailure) as error:
        runner.build(make_request())
    assert error.value.failure.code == ErrorCode.UNAVAILABLE
    assert [method for method, *_ in calls] == ["GET"]


@pytest.mark.parametrize("prompt", ["x" * 9000, "contraseña=un_secreto_de_prueba"])
def test_input_limits_and_credentials_apply_before_ollama(tmp_path, prompt):
    from timba.runtime.local_builder import OllamaBuildRunner

    transport, calls = transport_for(package())
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), Ollama(request=transport))
    with pytest.raises(RuntimeFailure) as error:
        runner.build(make_request(specification={"instructions": prompt}))
    assert error.value.failure.code == ErrorCode.INVALID_INPUT
    assert not calls and not list(tmp_path.iterdir())


def test_repair_reads_only_the_project_candidate(tmp_path):
    from timba.runtime.local_builder import OllamaBuildRunner

    original = package()
    transport, calls = transport_for(original)
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), Ollama(request=transport))
    first = make_request()
    previous = runner.build(first).artifact_refs
    with pytest.raises(RuntimeFailure):
        runner.build(make_request(previous_artifacts=previous))
    follow_up = make_request(project_id=first.project_id, previous_artifacts=previous)
    original["files"][0]["content"] += "\n"
    assert runner.build(follow_up).artifact_refs != previous
    assert "def label()" in calls[-1][-1]["messages"][-1]["content"]
    assert [method for method, *_ in calls] == ["GET", "POST", "GET", "POST"]


def test_explicit_coder_model_requires_its_own_digest_and_receipt(tmp_path, monkeypatch):
    from timba.runtime.local_builder import OllamaBuildRunner

    model = "qwen2.5-coder:3b"
    digest = "f72c60cabf6237b07f6e632b2c48d533cef25eda2efbd34bed21c5e9c01e6225"
    store = ArtifactStore(tmp_path)
    monkeypatch.setenv("OLLAMA_MODEL", model)
    runner = OllamaBuildRunner.from_env(store)
    runner.ollama.request, calls = transport_for(package(), model=model, digest=DIGEST)
    with pytest.raises(RuntimeFailure) as mismatch:
        runner.build(make_request())
    assert mismatch.value.failure.code == ErrorCode.UNAVAILABLE
    assert [method for method, *_ in calls] == ["GET"]

    runner.ollama.request, calls = transport_for(package(), model=model, digest=digest)
    request = make_request()
    ref, = runner.build(request).artifact_refs
    assert calls[-1][-1]["model"] == model
    assert runner.report(request.project_id, ref).model == model
    default = OllamaBuildRunner(store, Ollama(request=lambda *args, **kwargs: pytest.fail("unexpected call")))
    with pytest.raises(RuntimeFailure) as conflict:
        default.build(request)
    assert conflict.value.failure.code == ErrorCode.INVALID_INPUT


def test_unchanged_repair_is_logged_and_never_published(tmp_path, caplog):
    from timba.runtime.local_builder import OllamaBuildRunner

    original = package()
    original["files"][0]["content"] = original["files"][0]["content"].replace("\n", "\r\n")
    runner = OllamaBuildRunner(ArtifactStore(tmp_path), Ollama(request=transport_for(original)[0]))
    initial = make_request()
    previous = runner.build(initial).artifact_refs
    repair = make_request(project_id=initial.project_id, previous_artifacts=previous)
    with pytest.raises(RuntimeFailure, match="idéntico") as error:
        runner.build(repair)
    assert error.value.failure.code == ErrorCode.INVALID_OUTPUT
    assert str(repair.operation_id) in caplog.text and previous[0] in caplog.text
    assert not (tmp_path / str(initial.project_id) / str(repair.operation_id)).exists()
    assert not (tmp_path / str(initial.project_id) / f".ollama-{repair.operation_id}.json").exists()


@pytest.mark.parametrize("key,value", [("OLLAMA_BASE_URL", "https://example.org:443"),
                                      ("OLLAMA_MODEL", "other-cloud"), ("MAX_COST_USD", "1")])
def test_configuration_rejects_remote_or_paid_mode(tmp_path, monkeypatch, key, value):
    from timba.runtime.local_builder import OllamaBuildRunner

    monkeypatch.setenv(key, value)
    with pytest.raises(ValueError):
        OllamaBuildRunner.from_env(ArtifactStore(tmp_path))
