"""Opt-in tests for local services. External inference is never used here."""

import os
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from timba.runtime.models import ModelCall, Ollama
from timba.runtime.sandbox import DockerSandbox


@pytest.mark.skipif(os.getenv("TIMBA_TEST_OLLAMA") != "1", reason="requiere Ollama local")
def test_local_ollama_generation():
    provider = Ollama()
    assert provider.available()
    result = provider.generate(ModelCall(
        operation_id=uuid4(), prompt="Responde con la palabra listo.", max_tokens=24, timeout_seconds=40,
    ))
    assert result.model == "qwen3:1.7b"
    assert "listo" in result.text.casefold()


@pytest.mark.skipif(not os.getenv("TIMBA_TEST_DOCKER_IMAGE"), reason="requiere Docker rootless e imagen local")
def test_local_rootless_docker(tmp_path: Path):
    sandbox = DockerSandbox(tmp_path, image=os.environ["TIMBA_TEST_DOCKER_IMAGE"])
    workspace = tmp_path / "smoke"
    workspace.mkdir()
    sample = workspace / "result.txt"
    sample.write_text("aislado")
    code = (
        "import os, socket, pathlib; "
        "assert os.getuid() != 0; assert socket.if_nameindex() == [(1, 'lo')]; "
        "print(pathlib.Path('result.txt').read_text())"
    )
    result = sandbox.run(workspace, ["python", "-I", "-c", code], 20)
    assert result.exit_code == 0
    assert result.stdout.strip() == "aislado"


@pytest.mark.skipif(not os.getenv("TIMBA_TEST_LOCAL_SUM_REF"), reason="requiere un candidato local de suma")
def test_generated_sum_against_trusted_observations():
    from timba.runtime.artifacts import ArtifactStore

    store = ArtifactStore(Path(os.environ["TIMBA_M05_ARTIFACT_ROOT"]))
    workspace = store.resolve(UUID(os.environ["TIMBA_TEST_LOCAL_SUM_PROJECT"]), os.environ["TIMBA_TEST_LOCAL_SUM_REF"])
    sandbox = DockerSandbox(store.root, image=os.environ["TIMBA_TEST_DOCKER_IMAGE"])
    # This code comes from the test operator, separately from the candidate and its own tests.
    probe = """
import math
import sys
sys.path.insert(0, "/workspace")
from suma import sumar
assert sumar(14, 27) == 41
assert sumar(-8, 3) == -5
assert sumar(0, 0) == 0
assert sumar(-7, -6) == -13
assert math.isclose(sumar(1.125, 0.25), 1.375)
print("5 observaciones aprobadas")
"""
    result = sandbox.run(workspace, ["python", "-I", "-c", probe], 25)
    assert (result.exit_code, result.stdout.strip(), result.stderr) == (0, "5 observaciones aprobadas", "")
