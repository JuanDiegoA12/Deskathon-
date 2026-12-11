"""Opt-in tests for local services. External inference is never used here."""

import os
from pathlib import Path
from uuid import uuid4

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
