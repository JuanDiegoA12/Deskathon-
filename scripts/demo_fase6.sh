#!/usr/bin/env bash
# Arranque manual de Timba en Fedora. Las inferencias empiezan en la interfaz.
set +x
set -euo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

python=.venv/bin/python
[[ -x "$python" ]] || { echo "Falta el entorno Python existente .venv." >&2; exit 1; }
[[ "$(getenforce)" == Enforcing ]] || { echo "El preflight requiere SELinux Enforcing." >&2; exit 1; }
: "${TIMBA_M05_DOCKER_IMAGE:?Indica el SHA-256 local aprobado de timba-sandbox:local}"

export FREE_ONLY=true MAX_COST_USD=0 TIMBA_PROFILE=local
export TIMBA_DOCKER_CONTEXT="${TIMBA_DOCKER_CONTEXT:-rootless}"
export OLLAMA_BASE_URL="${OLLAMA_BASE_URL:-http://127.0.0.1:11434}"
export TIMBA_M05_SEARCH_ENDPOINT="${TIMBA_M05_SEARCH_ENDPOINT:-http://127.0.0.1:8888/search}"
export TIMBA_M05_SEARCH_LOOPBACK=true
export TIMBA_M05_SOURCE_HOSTS=docs.python.org
export TIMBA_M05_PUBLIC_TOPICS=CSV
export TIMBA_M05_LOCAL_RUNTIME_ID=fase6-csv-duplicados
export TIMBA_FINAL_PROBES_FACTORY=tests.acceptance.csv_duplicates_probes:csv_duplicates_probes
export TIMBA_RUNTIME_FACTORY=timba.final_demo:create_runtime
export TIMBA_M05_DOCKER_IMAGE

exec "$python" -B -u - <<'PYTHON'
import logging
import secrets
import os
import re
import tempfile
import uvicorn
from pathlib import Path
from timba.demo_listener import prepare_workspace, reserve_listener
from time import monotonic
from uuid import uuid4

from timba.contracts import RuntimeFailure, SearchRequest
from timba.final_demo import _operator_probes
from timba.public_research import SearxngSearchProvider
from timba.runtime.local_builder import _APPROVED_MODELS
from timba.runtime.models import Ollama
from timba.runtime.sandbox import DockerSandbox
from timba.storage import SQLiteStore

listener = reserve_listener()
demo_dir = prepare_workspace(Path.home(), persistent=os.getenv("TIMBA_PORTABLE_LIBRARY") == "1")
os.environ["TIMBA_DB"] = str(demo_dir / "proyectos.sqlite3")
root = demo_dir / "artefactos"
root.mkdir(mode=0o700, exist_ok=True)
if root.is_symlink() or not root.is_dir():
    raise SystemExit("El almacén de artefactos debe ser un directorio local.")
os.environ["TIMBA_M05_ARTIFACT_ROOT"] = str(root)
print(f"Expediente local de la demo {demo_dir}")
image = os.environ["TIMBA_M05_DOCKER_IMAGE"]
sandbox_code = """
import errno
import os
import pathlib
import socket
import pytest

assert pytest.__version__
assert os.geteuid() == 65534 and socket.if_nameindex() == [(1, 'lo')]
status = dict(line.split(':', 1) for line in pathlib.Path('/proc/self/status').read_text().splitlines()
              if ':' in line)
assert status['Seccomp'].strip() == '2' and status['NoNewPrivs'].strip() == '1'
assert int(status['CapEff'].strip(), 16) == 0
limits = pathlib.Path('/sys/fs/cgroup')
quota, period = (limits / 'cpu.max').read_text().split()
assert int(quota) == int(period)
assert int((limits / 'memory.max').read_text()) == 512 * 1024 * 1024
assert int((limits / 'pids.max').read_text()) == 64
assert pathlib.Path('control.txt').read_text() == 'timba'
try:
    with open('nueva-escritura.txt', 'x'):
        raise AssertionError('workspace con escritura')
except OSError as error:
    assert error.errno in (errno.EROFS, errno.EACCES)
print('sandbox verificado')
"""

try:
    if (os.environ["FREE_ONLY"], os.environ["MAX_COST_USD"], os.environ["TIMBA_PROFILE"]) != ("true", "0", "local"):
        raise ValueError("Se requiere el perfil local de costo cero.")
    probe_ids = tuple(probe.criterion_id for probe in _operator_probes(os.environ["TIMBA_FINAL_PROBES_FACTORY"]))
    if probe_ids != ("CSV_DUPLICADOS",):
        raise ValueError("Se requiere el catálogo exclusivo de CSV_DUPLICADOS.")

    sandbox = DockerSandbox(root, image=image)
    status = sandbox.status()
    if not status.rootless or not status.limits_available:
        raise ValueError("Docker debe usar rootless, cgroup v2, seccomp y delegación de recursos.")
    approved = sandbox._invoke(["--context", status.context, "image", "inspect",
                                "--format", "{{.Id}}", "timba-sandbox:local"], 5)
    if approved.exit_code != 0 or approved.stdout.strip() != image:
        raise ValueError("El SHA aprobado no coincide con el ID local de timba-sandbox:local.")
    with tempfile.TemporaryDirectory(dir=root, prefix=".preflight-") as temporary:
        workspace = Path(temporary)
        (workspace / "control.txt").write_text("timba", encoding="utf-8")
        result = sandbox.run(workspace, ["python", "-I", "-c", sandbox_code], 25)
        if (result.exit_code, result.stdout.strip(), result.stderr) != (0, "sandbox verificado", ""):
            raise ValueError("Falló el control efectivo de Docker, del montaje privado o de Python y Pytest.")
    print(f"Docker rootless y límites efectivos verificados con {image}.")

    model_tags = Ollama(os.environ["OLLAMA_BASE_URL"]).model_tags(monotonic() + 8)
    for name, digest in _APPROVED_MODELS.items():
        matches = [tag for tag in model_tags if isinstance(tag, dict) and tag.get("name") == name]
        if len(matches) != 1 or matches[0].get("digest") != digest:
            raise ValueError(f"Falta el modelo local aprobado {name} o su huella no coincide.")
    print("Ollama disponible y huellas verificadas para ambos modelos locales.")

    endpoint = os.environ["TIMBA_M05_SEARCH_ENDPOINT"]
    if not re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{0,4}/search", endpoint):
        raise ValueError("El endpoint de SearXNG debe ser local en 127.0.0.1.")
    result = SearxngSearchProvider(endpoint, allow_local=True).search(SearchRequest(
        operation_id=uuid4(), query="Python csv standard library documentation", limit=3, timeout_seconds=15,
    ))
    if not result.hits:
        raise ValueError("SearXNG no devolvió fuentes públicas HTTPS para el preflight.")
    print(f"SearXNG respondió con {len(result.hits)} fuentes HTTPS.")

    SQLiteStore(os.environ["TIMBA_DB"])
except RuntimeFailure as error:
    raise SystemExit(f"Preflight detenido ({error.failure.code}): {error.failure.message}") from None
except (OSError, ValueError) as error:
    raise SystemExit(f"Preflight detenido: {error}") from None

token = secrets.token_urlsafe(32)
with tempfile.NamedTemporaryFile(mode="w", encoding="ascii", dir=demo_dir, delete=False) as private:
    private.write(token + "\n")
os.replace(private.name, demo_dir / "token")
os.environ["TIMBA_API_TOKEN"] = token
print("Preflight aprobado con costo de API USD 0.")
print(f"Abre http://127.0.0.1:8000 e introduce el token del archivo privado {demo_dir}/token")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
config = uvicorn.Config("timba.runtime.deployment:create_app", factory=True, host="127.0.0.1",
                        port=8000, proxy_headers=False, limit_concurrency=16, workers=1, access_log=False)
with listener:
    uvicorn.Server(config).run(sockets=[listener])
PYTHON
