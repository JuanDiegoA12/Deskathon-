import json
from threading import Event

import pytest

from timba.contracts import ErrorCode, RuntimeFailure
from timba.runtime.process import ProcessResult

MODEL = "opencode/big-pickle"


def price_entry():
    return {"id": "big-pickle", "owned_by": "opencode", "type": "chat",
            "api": {"chat-completions": {"base_url": "https://opencode.ai/inference/openai/v1"}},
            "cost": {"text": {"input": {"price": 0, "cache": {"read": 0, "write": 0}},
                              "output": {"price": 0}}}}


@pytest.mark.parametrize("change", ["valid", "missing", "paid", "wrong_owner", "wrong_api", "duplicate", "unknown"])
def test_prices_fail_closed(change):
    from timba.runtime.zen_price import ZeroPrice

    row = price_entry()
    catalog = {"data": [row]}
    if change == "missing":
        row["cost"]["text"].pop("output")
    if change == "paid":
        row["cost"]["text"]["input"]["cache"]["write"] = 0.1
    if change == "wrong_owner":
        row["owned_by"] = "other"
    if change == "wrong_api":
        row["api"]["chat-completions"]["base_url"] = "https://example.org"
    if change == "duplicate":
        catalog["data"].append(row)
    model = "opencode/unknown" if change == "unknown" else MODEL
    assert ZeroPrice(read=lambda: catalog)(model) is (change == "valid")


def test_price_propagates_provider_unavailability_without_emitting_catalog():
    from timba.runtime.zen_price import ZeroPrice

    def failed():
        raise TimeoutError("sensitive http message")

    assert ZeroPrice(read=failed)(MODEL) is False


def test_isolated_command_never_exposes_host_environment(tmp_path, monkeypatch):
    from timba.runtime.opencode_docker import DockerOpenCode

    binary = tmp_path / "opencode"
    binary.write_bytes(b"operator binary")
    monkeypatch.setenv("OPENCODE_API_KEY", "private")
    image = "sha256:" + "a" * 64
    runner = DockerOpenCode(tmp_path, image, binary, __import__("hashlib").sha256(binary.read_bytes()).hexdigest())
    seed = tmp_path / "seed"
    seed.mkdir()
    cmd = runner.command("isolated", seed, tmp_path / "relay.sock", ["--probe"])
    assert cmd[cmd.index("--network") + 1] == "none"
    assert cmd[cmd.index("--user") + 1] == "65534:65534"
    assert cmd[cmd.index("--cap-drop") + 1] == "ALL"
    assert cmd[cmd.index("--memory") + 1] == "512m"
    assert cmd[cmd.index("--pids-limit") + 1] == "64"
    assert "--read-only" in cmd and "no-new-privileges=true" in cmd
    assert cmd[-1] == "--probe"
    assert "docker.sock" not in repr(cmd) and "private" not in runner.sandbox._env.values()
    assert "expected.json" not in repr(cmd) and "target=/seed,readonly" in repr(cmd)
    assert "target=/opt/timba/relay.sock,readonly" in repr(cmd)


def test_executor_validates_request_and_honors_preexisting_cancel(tmp_path):
    import hashlib
    from timba.runtime.opencode_docker import DockerOpenCode

    binary = tmp_path / "opencode"
    binary.write_bytes(b"trusted")
    shutil_digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    runner = DockerOpenCode(tmp_path, "sha256:" + "a" * 64, binary, shutil_digest)
    path = tmp_path / "stage"
    path.mkdir()
    event = Event()
    event.set()
    args = ["opencode", "run", "--model", MODEL, "--format", "json", "--standalone", "--", "Demo"]
    with pytest.raises(RuntimeFailure) as error:
        runner(args, path, 10, event)
    assert error.value.failure.code == ErrorCode.CANCELLED
    with pytest.raises(RuntimeFailure) as error:
        runner(["opencode", "run", "injected"], path, 10, None)
    assert error.value.failure.code == ErrorCode.INVALID_INPUT


def test_result_rejects_escape_paths_and_requires_final_package(tmp_path):
    import base64
    from timba.runtime.opencode_docker import unpack_result

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    content = base64.b64encode(b"outcome").decode()
    for lines in ("{}", 'TIMBA_ARTIFACTS:' + json.dumps({"../leak": content})):
        with pytest.raises(RuntimeFailure):
            unpack_result(ProcessResult(0, lines, ""), workspace)
    assert not (tmp_path / "leak").exists()
    result = unpack_result(ProcessResult(
        0, '{"type":"step_finish"}\nTIMBA_ARTIFACTS:' + json.dumps({"app.py": content}), "",
    ), workspace)
    assert json.loads(result.stdout) == {"type": "step_finish"}
    assert (workspace / "app.py").read_bytes() == b"outcome"


def test_trusted_deployment_wires_ats_probes_unchanged(tmp_path, monkeypatch):
    from timba.m05_runtime import _deployment
    from timba.runtime import deployment
    from tests.acceptance.ats_probes import ats_probes

    monkeypatch.setenv("TIMBA_M05_DEPLOYMENT", "timba.runtime.deployment:create_deployment")
    monkeypatch.setenv("FREE_ONLY", "true")
    monkeypatch.setenv("MAX_COST_USD", "0")
    monkeypatch.setenv("TIMBA_M05_ARTIFACT_ROOT", str(tmp_path))
    monkeypatch.setenv("TIMBA_M05_DOCKER_IMAGE", "sha256:" + "a" * 64)
    monkeypatch.setenv("TIMBA_M05_OPENCODE_BINARY", "/not-used")
    monkeypatch.setenv("TIMBA_M05_OPENCODE_SHA256", "a" * 64)
    monkeypatch.setattr(deployment, "DockerOpenCode", lambda *args: FakeExecutor())
    monkeypatch.setattr(deployment, "ZeroPrice", lambda: lambda model: model == MODEL)
    hooks = _deployment()
    assert hooks.probes == ats_probes()
    assert hooks.free_model_check(MODEL)
    assert isinstance(hooks.isolated_execute, FakeExecutor)


class FakeExecutor:
    def preflight(self):
        return None

    def __call__(self, *args):
        raise AssertionError("preflight must not run inference")


def test_native_provider_free_quota_survives_unsuccessful_exit(tmp_path):
    from uuid import uuid4
    from timba.contracts import BuildRequest
    from timba.runtime.artifacts import ArtifactStore
    from timba.runtime.builder import BuildOptions, OpenCodeRunner

    event = {"type": "error", "error": {"type": "provider.free-limit", "status": 429,
                                        "message": "private response must not escape"}}
    runner = OpenCodeRunner(
        ArtifactStore(tmp_path), isolated_execute=lambda *args: ProcessResult(1, json.dumps(event), ""),
        free_model_check=lambda model: True,
    )
    request = BuildRequest(operation_id=uuid4(), project_id=uuid4(), specification={"synthetic": True})
    with pytest.raises(RuntimeFailure) as error:
        runner.build(request, options=BuildOptions(public=True, external_allowed=True))
    assert error.value.failure.code == ErrorCode.QUOTA_EXHAUSTED
    assert "private" not in str(error.value)
    assert not (tmp_path / str(request.project_id) / str(request.operation_id)).exists()


@pytest.mark.parametrize("request_line", [
    b"CONNECT example.org:443 HTTP/1.1\r\n\r\n",
    b"CONNECT opencode.ai:80 HTTP/1.1\r\n\r\n",
    b"GET https://opencode.ai/ HTTP/1.1\r\n\r\n",
])
def test_gateway_blocks_every_other_authority_and_method(tmp_path, monkeypatch, request_line):
    import socket
    from time import monotonic
    from timba.runtime import opencode_docker

    def outbound(_):
        pytest.fail("No debe abrirse una conexión de salida")

    monkeypatch.setattr(opencode_docker, "_open_https", outbound)
    path = tmp_path / "proxy"
    with opencode_docker._gateway(path, monotonic() + 5, None):
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(2)
            client.connect(str(path))
            client.sendall(request_line)
            assert client.recv(1024).startswith(b"HTTP/1.1 403")


def test_system_policy_is_readable_with_restrictive_umask(tmp_path, monkeypatch):
    import os
    import stat
    from contextlib import nullcontext
    from pathlib import Path
    from time import monotonic

    from timba.runtime import opencode_docker
    from timba.runtime.sandbox import DockerStatus

    executor = opencode_docker.DockerOpenCode(tmp_path, "sha256:" + "a" * 64, tmp_path / "opencode", "a" * 64)
    monkeypatch.setattr(executor, "_check_binary", lambda: None)
    monkeypatch.setattr(executor.sandbox, "status", lambda *args: DockerStatus("rootless", True, True))
    monkeypatch.setattr(executor.sandbox, "_check_image", lambda *args: None)
    monkeypatch.setattr(opencode_docker, "_gateway", lambda *args: nullcontext())

    def run_container(context, name, command, deadline, cancel):
        mount = next(arg for arg in command if arg.endswith("target=/etc/opencode/opencode.json,readonly"))
        path = Path(mount.removeprefix("type=bind,source=").split(",", 1)[0])
        assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
        assert stat.S_IMODE(path.stat().st_mode) == 0o444
        return ProcessResult(0, opencode_docker.PROBE_OK, "")

    monkeypatch.setattr(executor.sandbox, "_run_container", run_container)
    umask = os.umask(0o077)
    try:
        assert executor._run(["--probe"], None, monotonic() + 5, None).exit_code == 0
    finally:
        os.umask(umask)


def test_explicit_local_deployment_keeps_real_ats_gates_and_no_external_ports(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from timba.contracts import SearchResponse
    from timba.runtime import deployment
    from tests.acceptance.ats_probes import ats_probes

    monkeypatch.setenv("TIMBA_DB", str(tmp_path / "phase5.sqlite3"))
    monkeypatch.setenv("TIMBA_M05_ARTIFACT_ROOT", str(tmp_path))
    monkeypatch.setenv("TIMBA_M05_DOCKER_IMAGE", "sha256:" + "a" * 64)
    monkeypatch.setenv("TIMBA_M05_PUBLIC_TOPICS", "conciliación contable,CSV")
    monkeypatch.setenv("TIMBA_M05_SEARCH_ENDPOINT", "http://127.0.0.1:8888/search")
    monkeypatch.setenv("TIMBA_M05_SEARCH_LOOPBACK", "true")
    monkeypatch.setenv("TIMBA_M05_LOCAL_RUNTIME_ID", "ats-ollama-test")
    monkeypatch.setenv("FREE_ONLY", "true")
    monkeypatch.setenv("MAX_COST_USD", "0")
    monkeypatch.setattr(deployment, "create_deployment", lambda: pytest.fail("OpenCode selected"))
    monkeypatch.setattr(deployment.Ollama, "available", lambda self: True)
    monkeypatch.setattr(deployment.DockerSandbox, "status",
                        lambda self: SimpleNamespace(rootless=True, limits_available=True, context="rootless"))
    monkeypatch.setattr(deployment.DockerSandbox, "_check_image", lambda *args: None)
    monkeypatch.setattr(deployment.SearxngSearchProvider, "search", lambda *args: SearchResponse(hits=[]))

    runtime = deployment.create_local_runtime()
    assert runtime.model_is_local and runtime.runners_are_local
    assert runtime.runtime_id == "ats-ollama-test"
    assert runtime.model.router.ollama.model == "qwen3:1.7b"
    assert runtime.model.router.remote == ()
    assert runtime.build.runner.ollama.model == "qwen2.5-coder:3b"
    assert runtime.design_coverage.__self__ is runtime.test
    assert runtime.test.require_security is True
    assert runtime.test.authorized_probes["cli"]["ats_reconciliacion"] == ats_probes()[0]
    assert runtime.acceptance_catalog["cli"][0].id == "ATS_RECONCILIACION"
    assert runtime.artifact_resolver is not None


def test_explicit_local_structured_model_passes_core_schema_to_ollama():
    from uuid import uuid4
    from timba.contracts import ModelRequest
    from timba.m05_runtime import LocalJsonModel
    from timba.runtime.deployment import _StructuredOllama
    from timba.runtime.models import ModelRouter

    schema = {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]}

    schema["properties"]["acceptance_criteria"] = {"type": "array"}
    schema["properties"]["deliverables"] = {"type": "array"}

    def request(method, url, *, timeout, headers, payload):
        assert (method, url) == ("POST", "http://127.0.0.1:11434/api/chat")
        assert payload["format"] == schema
        assert payload["options"]["temperature"] == 0
        assert payload["keep_alive"] == 0
        assert json.loads(payload["messages"][-1]["content"]) == {"input": {"subject": "sintético"}}
        assert len(payload["messages"]) == 1
        return {"model": "qwen3:1.7b", "done": True, "message": {"content": '{"answer":"válida"}'}}

    model = LocalJsonModel(ModelRouter(_StructuredOllama(request=request)))
    response = model.generate(ModelRequest(operation_id=uuid4(), prompt=json.dumps(
        {"input": {"subject": "sintético"}, "response_schema": schema},
    )))
    assert response.model == "qwen3:1.7b"
    assert json.loads(response.text) == {"answer": "válida"}
