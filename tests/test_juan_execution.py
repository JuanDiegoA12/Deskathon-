import json
from uuid import uuid4

import pytest

from timba.contracts import BuildRequest, ErrorCode, RuntimeFailure, TestRequest as ValidationRequest


def test_docker_invocation_is_constrained(tmp_path):
    from timba.runtime.sandbox import DockerSandbox

    workspace = tmp_path / "project"
    workspace.mkdir()
    sandbox = DockerSandbox(tmp_path, image="sha256:" + "a" * 64)
    args = sandbox.command("timba-fixture", workspace, ["python", "-V"])
    assert args[args.index("--network") + 1] == "none"
    assert args[args.index("--pids-limit") + 1] == "64"
    assert args[args.index("--user") + 1] == "65534:65534"
    assert args[args.index("--cap-drop") + 1] == "ALL"
    assert args[args.index("--pull") + 1] == "never"
    assert "--read-only" in args and "no-new-privileges=true" in args
    assert args[args.index("--mount") + 1].endswith("target=/workspace,readonly")


def test_docker_unavailable_returns_shared_failure(tmp_path):
    from timba.runtime.sandbox import DockerSandbox

    project = tmp_path / "project"
    project.mkdir()
    sandbox = DockerSandbox(tmp_path, image="sha256:" + "a" * 64, binary="/no/docker")
    with pytest.raises(RuntimeFailure) as error:
        sandbox.run(project, ["python", "-V"], 5)
    assert error.value.failure.code == ErrorCode.UNAVAILABLE


def test_opencode_collects_json_events_and_artifacts_without_host_execution(tmp_path):
    from timba.runtime.artifacts import ArtifactStore
    from timba.runtime.builder import BuildOptions, OpenCodeRunner
    from timba.runtime.process import ProcessResult

    request = BuildRequest(operation_id=uuid4(), project_id=uuid4(), specification={"name": "demo"})
    calls = []

    def execute(args, cwd, timeout, cancel):
        calls.append(args)
        assert args[:4] == ["opencode", "run", "--model", "opencode/big-pickle"]
        assert args[args.index("--format") + 1] == "json"
        (cwd / "app.py").write_text("print(1)\n")
        events = [
            {"type": "step_start", "part": {}},
            {"type": "text", "part": {"text": "creado"}},
            {"type": "step_finish", "part": {"tokens": {"input": 4, "output": 2}, "cost": 0}},
        ]
        return ProcessResult(0, "\n".join(map(json.dumps, events)), "")

    store = ArtifactStore(tmp_path)
    runner = OpenCodeRunner(store, isolated_execute=execute, free_model_check=lambda _: True)
    options = BuildOptions(public=True, external_allowed=True)
    result = runner.build(request, options=options)
    assert runner.build(request, options=options) == result
    assert len(calls) == 1
    assert (store.resolve(request.project_id, result.artifact_refs[0]) / "app.py").is_file()
    assert runner.report(request.operation_id).usage.prompt_tokens == 4


def test_opencode_default_blocks_before_creating_artifacts(tmp_path):
    from timba.runtime.artifacts import ArtifactStore
    from timba.runtime.builder import BuildOptions, OpenCodeRunner

    request = BuildRequest(operation_id=uuid4(), project_id=uuid4(), specification={})
    with pytest.raises(RuntimeFailure) as error:
        OpenCodeRunner(ArtifactStore(tmp_path)).build(
            request, options=BuildOptions(public=True, external_allowed=True),
        )
    assert error.value.failure.code == ErrorCode.UNAVAILABLE
    assert not list(tmp_path.iterdir())


def test_opencode_rejects_invalid_and_error_events():
    from timba.runtime.builder import parse_events

    for stdout in ("invalid json", '{"type":"error","error":{"message":"token privado"}}'):
        with pytest.raises(RuntimeFailure) as error:
            parse_events(stdout)
        assert "token privado" not in str(error.value)


def test_artifact_manifest_and_functional_failure(tmp_path):
    from timba.runtime.artifacts import ArtifactStore
    from timba.runtime.process import ProcessResult
    from timba.runtime.validation import Validator

    project, operation = uuid4(), uuid4()
    store = ArtifactStore(tmp_path)
    directory = tmp_path / str(project) / str(operation)
    directory.mkdir(parents=True)
    (directory / "app.py").write_text("def amount():\n    return 1\n")
    (directory / "test_app.py").write_text("def test_amount():\n    assert False\n")
    (directory / "README.md").write_text("Ejecuta pytest.")
    (directory / "timba.json").write_text(json.dumps({
        "entrypoint": "app.py", "readme": "README.md", "tests": ["test_app.py"],
        "dependencies": [],
    }))

    class Sandbox:
        def run(self, path, args, timeout):
            assert path == directory
            return ProcessResult(1, 'TIMBA_JUNIT:<testsuite tests="1" failures="1" errors="0" skipped="0"/>\n', "")

    validator = Validator(store, Sandbox())
    request = ValidationRequest(operation_id=uuid4(), project_id=project, artifact_refs=[str(operation)])
    result = validator.test(request)
    assert not result.passed
    assert validator.report(request.operation_id).failed == 1


def test_validator_rejects_traversal_and_skipped_only(tmp_path):
    from timba.runtime.artifacts import safe_path
    from timba.runtime.validation import junit_counts

    with pytest.raises(RuntimeFailure):
        safe_path(tmp_path, "../escape")
    counts = junit_counts('TIMBA_JUNIT:<testsuite tests="1" failures="0" errors="0" skipped="1"/>')
    assert (counts.executed, counts.passed, counts.skipped) == (0, 0, 1)


def test_validator_reports_insecure_shell_commands(tmp_path):
    from timba.runtime.validation import inspect_python

    source = tmp_path / "app.py"
    source.write_text('import subprocess as sp\nsp.run("rm output", shell=True)\n')
    assert any("shell=True" in issue for issue in inspect_python(source))
