"""Rootless OpenCode execution with a dedicated workspace and fixed HTTPS egress."""

import base64
import binascii
import hashlib
import json
import logging
import re
import socket
import socketserver
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore, Event, Thread
from time import monotonic
from uuid import uuid4

from timba.contracts import ErrorCode, RuntimeFailure
from timba.public_research import _resolve
from timba.runtime.artifacts import artifact_files, copy_tree, safe_path
from timba.runtime.builder import _FREE_CANDIDATES
from timba.runtime.core import acquire, failure, remaining
from timba.runtime.opencode_worker import (
    ARTIFACT_BYTES, ARTIFACT_COUNT, ARTIFACT_PREFIX, PROBE_OK, reserved_path, shuttle,
)
from timba.runtime.process import ProcessResult
from timba.runtime.sandbox import DockerSandbox

log = logging.getLogger(__name__)
HOST = "opencode.ai"
_CONNECT = {b"CONNECT opencode.ai:443 HTTP/1.0\r\n", b"CONNECT opencode.ai:443 HTTP/1.1\r\n"}
_WORKER = Path(__file__).with_name("opencode_worker.py").resolve()
_POLICY = {
    "update": "disable", "snapshots": False,
    "permissions": [
        {"action": action, "resource": "*", "effect": effect}
        for action, effect in [("*", "deny"), ("read", "allow"), ("edit", "allow"),
                               ("glob", "allow"), ("grep", "allow")]
    ],
    "policies": [
        {"action": "provider.use", "resource": "*", "effect": "deny"},
        {"action": "provider.use", "resource": "opencode", "effect": "allow"},
        {"action": "mcp.use", "resource": "*", "effect": "deny"},
    ],
}


def _open_https(deadline: float):
    for family, socktype, proto, address in _resolve(HOST, deadline):
        upstream = socket.socket(family, socktype, proto)
        try:
            upstream.settimeout(min(3, remaining(deadline)))
            upstream.connect((address[0], 443, *address[2:]))
            return upstream
        except OSError:
            upstream.close()
    raise OSError("no allowed endpoint")


class _Gateway(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    block_on_close = False

    def __init__(self, path, deadline, cancel, closed):
        self.deadline, self.cancel, self.closed = deadline, cancel, closed
        self.slots = BoundedSemaphore(4)
        self.connections = BoundedSemaphore(40)
        super().__init__(str(path), _ConnectHandler)

    def stopping(self):
        return self.closed.is_set() or (self.cancel is not None and self.cancel.is_set())


class _ConnectHandler(socketserver.StreamRequestHandler):
    def handle(self):
        if not self.server.slots.acquire(blocking=False):
            return
        try:
            self.connection.settimeout(3)
            line = self.rfile.readline(1024)
            if line == b"TIMBA PROBE\n":
                self.wfile.write(b"TIMBA READY\n")
                return
            if line not in _CONNECT or not self.server.connections.acquire(blocking=False):
                self.wfile.write(b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n")
                return
            self._tunnel()
        except (OSError, RuntimeFailure, ValueError):
            pass
        finally:
            self.server.slots.release()

    def _tunnel(self):
        size = 0
        while not self.server.stopping():
            line = self.rfile.readline(4096)
            size += len(line)
            if not line.endswith(b"\r\n") or size > 8192:
                return
            if line == b"\r\n":
                break
        if self.server.stopping():
            return
        with _open_https(min(self.server.deadline, monotonic() + 8)) as upstream:
            self.wfile.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            log.info("opencode_tunnel_open host=%s", HOST)
            shuttle(self.connection, upstream, deadline=self.server.deadline,
                    limit=16 * 1024 * 1024, cancelled=self.server.stopping)


@contextmanager
def _gateway(path, deadline, cancel):
    closed = Event()
    with _Gateway(path, deadline, cancel, closed) as server:
        # Parent directory is private on the host. The mapped non-root UID in Docker
        # receives access to this single socket file through its explicit bind mount.
        path.chmod(0o666)
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        worker.start()
        try:
            yield
        finally:
            closed.set()
            server.shutdown()
            worker.join(timeout=1)


def unpack_result(result: ProcessResult, cwd: Path) -> ProcessResult:
    if result.exit_code:
        return result
    events = result.stdout.splitlines()
    records = [line for line in events if line.startswith(ARTIFACT_PREFIX)]
    if len(records) != 1 or events[-1] != records[0]:
        raise failure(ErrorCode.INVALID_OUTPUT, "OpenCode no devolvió un paquete final verificable.")
    try:
        files = json.loads(records[0][len(ARTIFACT_PREFIX):], object_pairs_hook=_unique_keys)
        if not isinstance(files, dict) or not 0 < len(files) <= ARTIFACT_COUNT:
            raise ValueError
        total = 0
        with TemporaryDirectory(dir=cwd.parent, prefix=".opencode-result-") as staging:
            stage = Path(staging)
            fresh = stage / "workspace"
            fresh.mkdir()
            for name, payload in files.items():
                destination = safe_path(fresh, name)
                if destination.relative_to(fresh).as_posix() != name or reserved_path(Path(name)):
                    raise ValueError
                data = base64.b64decode(payload, validate=True)
                total += len(data)
                if total > ARTIFACT_BYTES:
                    raise ValueError
                destination.parent.mkdir(parents=True, exist_ok=True)
                with destination.open("xb") as stream:
                    stream.write(data)
            artifact_files(fresh)
            cwd.rename(stage / "replaced")
            fresh.rename(cwd)
    except (TypeError, ValueError, binascii.Error, OSError, RuntimeFailure):
        raise failure(ErrorCode.INVALID_OUTPUT, "El paquete de OpenCode contiene archivos inválidos.") from None
    return ProcessResult(0, "\n".join(events[:-1]), result.stderr)


def _unique_keys(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError
        data[key] = value
    return data


class DockerOpenCode:
    def __init__(self, root: Path, image: str, binary: Path, digest: str):
        if not re.fullmatch(r"[a-f0-9]{64}", digest) or not binary.is_absolute():
            raise ValueError("Hace falta una ruta absoluta y una huella SHA-256 de OpenCode.")
        self.binary = binary
        self.digest = digest
        self.sandbox = DockerSandbox(root, image=image)

    def _check_binary(self):
        if not self.binary.is_file() or self.binary.resolve() != self.binary:
            raise failure(ErrorCode.UNAVAILABLE, "El binario aprobado de OpenCode no está disponible.")
        with self.binary.open("rb") as executable:
            if hashlib.file_digest(executable, "sha256").hexdigest() != self.digest:
                raise failure(ErrorCode.UNAVAILABLE, "El binario de OpenCode no coincide con su huella aprobada.")

    def command(self, name, seed, relay, args):
        command = self.sandbox.command(name, seed, ["/usr/local/bin/python", "-I", "/opt/timba/worker.py", *args])
        command[command.index("--mount") + 1] = f"type=bind,source={seed},target=/seed,readonly"
        mounts = {
            self.binary: "/opt/timba/opencode",
            _WORKER: "/opt/timba/worker.py",
            relay: "/opt/timba/relay.sock",
            relay.with_name("opencode.json"): "/etc/opencode/opencode.json",
        }
        insertion = command.index("--entrypoint")
        extra = ["--tmpfs", "/workspace:rw,noexec,nosuid,nodev,size=8m,mode=1777",
                 "--ulimit", "nofile=256:256", "--ulimit", "fsize=67108864:67108864"]
        for path, target in mounts.items():
            if any(char in str(path) for char in (",", '"', "\n", "\r")):
                raise failure(ErrorCode.INVALID_INPUT, "Ruta de montaje aislado inválida.")
            extra.extend(["--mount", f"type=bind,source={path},target={target},readonly"])
        command[insertion:insertion] = extra
        return command

    def preflight(self):
        result = self._run(["--probe"], None, monotonic() + 25, None)
        if result.exit_code or result.stdout.strip() != PROBE_OK:
            raise failure(ErrorCode.UNAVAILABLE, "El ejecutor de OpenCode no confirmó el aislamiento.")

    def __call__(self, args: list[str], cwd: Path, timeout: float, cancel: Event | None) -> ProcessResult:
        if cancel is not None and cancel.is_set():
            raise failure(ErrorCode.CANCELLED, "Construcción cancelada.")
        if (len(args) != 9 or args[:3] != ["opencode", "run", "--model"] or args[3] not in _FREE_CANDIDATES
                or args[4:8] != ["--format", "json", "--standalone", "--"]):
            raise failure(ErrorCode.INVALID_INPUT, "Argumentos no autorizados para OpenCode.")
        workspace = self.sandbox._workspace(cwd)
        result = self._run(args[1:], workspace, monotonic() + min(timeout, 600), cancel)
        return unpack_result(result, workspace)

    def _run(self, args, workspace, deadline, cancel):
        acquire(self.sandbox._slot, deadline, cancel)
        try:
            self._check_binary()
            status = self.sandbox.status(min(5, remaining(deadline)), cancel)
            if not status.rootless or not status.limits_available:
                raise failure(ErrorCode.UNAVAILABLE, "Docker no puede aislar OpenCode con los límites exigidos.")
            self.sandbox._check_image(status.context, min(5, remaining(deadline)), cancel)
            with (TemporaryDirectory(dir=self.sandbox.root, prefix=".open-seed-") as seed_name,
                  TemporaryDirectory(prefix="timba-oc-") as relay_name):
                seed = Path(seed_name)
                relay = Path(relay_name) / "relay.sock"
                model = args[2] if workspace is not None else "opencode/big-pickle"
                policy = {**_POLICY, "model": model}
                policy_path = relay.with_name("opencode.json")
                policy_path.write_text(json.dumps(policy), encoding="utf-8")
                # The unprivileged UID in Docker must be able to read this bind mount.
                # The parent directory on the host is private to the operator.
                policy_path.chmod(0o444)
                if workspace is not None:
                    if any(reserved_path(path.relative_to(workspace)) for path in artifact_files(workspace)):
                        raise failure(ErrorCode.INVALID_INPUT, "Una entrada de construcción contiene configuración reservada.")
                    copy_tree(workspace, seed, readable=True)
                else:
                    seed.chmod(0o755)
                name = f"timba-build-{uuid4().hex}"
                with _gateway(relay, deadline, cancel):
                    return self.sandbox._run_container(status.context, name, self.command(name, seed, relay, args),
                                                       deadline, cancel)
        except OSError:
            raise failure(ErrorCode.UNAVAILABLE, "No se pudo preparar el ejecutor aislado de OpenCode.") from None
        finally:
            self.sandbox._slot.release()
