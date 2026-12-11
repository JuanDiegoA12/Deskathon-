import json
import sys
from threading import Event, Timer
from uuid import uuid4

import pytest

from timba.contracts import BuildRequest, ErrorCode, RuntimeFailure


def test_docker_refuses_images_that_add_writable_volumes(tmp_path, monkeypatch):
    from timba.runtime.process import ProcessResult
    from timba.runtime.sandbox import DockerSandbox

    monkeypatch.setattr("os.getuid", lambda: 1000)

    def process(args, **kwargs):
        if args[1:3] == ["context", "inspect"]:
            return ProcessResult(0, "unix:///run/user/1000/docker.sock", "")
        if "info" in args:
            return ProcessResult(0, json.dumps({
                "SecurityOptions": ["name=rootless", "name=seccomp,profile=builtin"],
                "CgroupVersion": "2", "CgroupDriver": "systemd", "MemoryLimit": True,
                "PidsLimit": True, "CpuCfsQuota": True, "SwapLimit": True,
            }), "")
        if "inspect" in args and "image" in args:
            return ProcessResult(0, '{"/opt/cache":{}}', "")
        pytest.fail("No debe iniciarse un contenedor con volúmenes implícitos")

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    box = DockerSandbox(tmp_path, image="sha256:" + "f" * 64, context="rootless", process=process)
    with pytest.raises(RuntimeFailure) as error:
        box.run(workspace, ["python", "-V"], 5)
    assert error.value.failure.code == ErrorCode.UNAVAILABLE


@pytest.mark.parametrize("cancel,code", [(False, ErrorCode.TIMEOUT), (True, ErrorCode.CANCELLED)])
def test_process_timeout_or_cancellation_stops_the_group(cancel, code):
    from timba.runtime.process import run_process

    event = Event()
    timer = Timer(0.15, event.set)
    if cancel:
        timer.start()
    try:
        with pytest.raises(RuntimeFailure) as error:
            run_process([sys.executable, "-c", "import time; time.sleep(60)"],
                        timeout=2 if cancel else 0.15, cancel=event)
        assert error.value.failure.code == code
    finally:
        timer.cancel()
        if cancel:
            timer.join()


def test_opencode_timeout_discards_partial_artifacts(tmp_path):
    from timba.runtime.artifacts import ArtifactStore
    from timba.runtime.builder import BuildOptions, OpenCodeRunner

    def timeout(args, cwd, time_left, cancel):
        (cwd / "part.py").write_text("print(1)")
        raise TimeoutError

    operation = BuildRequest(project_id=uuid4(), operation_id=uuid4(), specification={"purpose": "demo"})
    runner = OpenCodeRunner(ArtifactStore(tmp_path), isolated_execute=timeout, free_model_check=lambda _: True)
    with pytest.raises(RuntimeFailure) as error:
        runner.build(operation, options=BuildOptions(public=True, external_allowed=True))
    assert error.value.failure.code == ErrorCode.TIMEOUT
    assert not list((tmp_path / str(operation.project_id)).iterdir())


def test_partial_open_code_metrics_are_unknown():
    from timba.runtime.builder import parse_events

    report = parse_events(
        '{"type":"step_finish","part":{"tokens":{"input":7,"output":1},"cost":0}}\n'
        '{"type":"step_finish","part":{"tokens":{"output":4}}}'
    )
    assert report.usage.prompt_tokens is None
    assert report.usage.completion_tokens == 5
    assert report.usage.cost_usd is None


def test_external_provider_rejects_obvious_credentials_before_transport():
    from timba.runtime.models import Groq, ModelCall

    def transport(*args, **kwargs):
        pytest.fail("Una llave detectada no puede salir del equipo")

    request = ModelCall(operation_id=uuid4(), prompt="Dato gsk_" + "x" * 27,
                        sensitivity="public", external_allowed=True)
    with pytest.raises(RuntimeFailure) as error:
        Groq(key="configured", free_account=True, request=transport).generate(request)
    assert error.value.failure.code == ErrorCode.INVALID_INPUT


def test_docker_runs_and_cleans_only_after_confirming_limits(tmp_path, monkeypatch):
    from timba.runtime.process import ProcessResult
    from timba.runtime.sandbox import DockerSandbox

    monkeypatch.setattr("os.getuid", lambda: 1000)
    workspace = tmp_path / "source"
    workspace.mkdir()
    original = workspace / "test.py"
    original.write_text("trusted fixture")
    calls = []

    def process(args, **kwargs):
        calls.append(args)
        if args[1:3] == ["context", "inspect"]:
            return ProcessResult(0, "unix:///run/user/1000/docker.sock", "")
        if "info" in args:
            return ProcessResult(0, json.dumps({
                "SecurityOptions": ["name=rootless", "name=seccomp,profile=builtin"],
                "CgroupVersion": "2", "CgroupDriver": "systemd", "MemoryLimit": True,
                "PidsLimit": True, "CpuCfsQuota": True, "SwapLimit": True,
            }), "")
        if "image" in args:
            return ProcessResult(0, "null", "")
        if args[3] == "run":
            assert str(workspace) not in " ".join(args)
            assert "--read-only" in args
            assert args[args.index("--network") + 1] == "none"
            return ProcessResult(0, "ok", "")
        assert args[3:5] == ["rm", "--force"]
        return ProcessResult(1, "", "No such container")

    sandbox = DockerSandbox(tmp_path, image="sha256:" + "a" * 64, context="rootless", process=process)
    assert sandbox.run(workspace, ["python", "-V"], 5).stdout == "ok"
    assert calls[-2][calls[-2].index("--name") + 1] == calls[-1][-1]
    assert list(tmp_path.iterdir()) == [workspace]
