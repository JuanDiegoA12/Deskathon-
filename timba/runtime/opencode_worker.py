"""Standard-library entry point copied into the isolated build environment."""

import base64
import json
import os
import re
import shutil
import socket
import socketserver
import stat
import subprocess
import sys
from pathlib import Path
from select import select
from threading import Thread
from time import monotonic

ARTIFACT_PREFIX = "TIMBA_ARTIFACTS:"
PROBE_OK = "TIMBA_ISOLATION_OK"
ARTIFACT_BYTES = 1024 * 1024
ARTIFACT_COUNT = 500
PROXY_SOCKET = "/opt/timba/relay.sock"
_TRUST_CONFIG = {"opencode.json", "opencode.jsonc", ".opencode", ".agents", ".git", ".mcp.json", ".claude"}


def shuttle(left, right, *, deadline: float, limit: int, cancelled=lambda: False):
    """Copy bounded bytes between two connected sockets until EOF or cancellation."""
    sent = 0
    while monotonic() < deadline and not cancelled():
        ready, _, _ = select([left, right], [], [], 0.2)
        for source in ready:
            target = right if source is left else left
            data = source.recv(65536)
            if not data:
                return
            sent += len(data)
            if sent > limit:
                return
            target.sendall(data)


class ProxyRelay(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            self.request.settimeout(3)
            with socket.socket(socket.AF_UNIX) as upstream:
                upstream.settimeout(3)
                upstream.connect(PROXY_SOCKET)
                shuttle(self.request, upstream, deadline=monotonic() + 600, limit=16 * 1024 * 1024)
        except OSError:
            pass


class RelayServer(socketserver.ThreadingTCPServer):
    daemon_threads = True


def check_isolation():
    status = Path("/proc/self/status").read_text()
    expected = (r"^Seccomp:\s+2$", r"^CapEff:\s+0+$", r"^NoNewPrivs:\s+1$")
    cg = Path("/sys/fs/cgroup")
    if (
        os.getuid() != 65534 or any(not re.search(pattern, status, re.M) for pattern in expected)
        or {name for _, name in socket.if_nameindex()} != {"lo"}
        or not 0 < int((cg / "memory.max").read_text()) <= 512 * 1024 * 1024
        or not 0 < int((cg / "pids.max").read_text()) <= 64
    ):
        raise ValueError("unexpected container isolation")
    quota, period = (cg / "cpu.max").read_text().split()
    if not 0 < int(quota) <= int(period):
        raise ValueError("unexpected CPU quota")
    if not os.statvfs("/").f_flag & os.ST_RDONLY or not os.statvfs("/seed").f_flag & os.ST_RDONLY:
        raise ValueError("unexpected writable mount")
    policy = Path("/etc/opencode/opencode.json")
    if not os.statvfs(policy).f_flag & os.ST_RDONLY:
        raise ValueError("unexpected writable OpenCode policy")
    json.loads(policy.read_text(encoding="utf-8"))
    if Path("/var/run/docker.sock").exists() or Path("/run/user/1000/docker.sock").exists():
        raise ValueError("unexpected Docker socket")


def reserved_path(path: Path) -> bool:
    return any(part in _TRUST_CONFIG or part.startswith(".env") for part in path.parts)


def collect_files() -> dict[str, str]:
    total = 0
    files: dict[str, str] = {}
    for path in Path(".").rglob("*"):
        info = path.lstat()
        if reserved_path(path):
            raise ValueError("reserved file")
        if stat.S_ISDIR(info.st_mode):
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("unexpected file type")
        total += info.st_size
        if total > ARTIFACT_BYTES or len(files) >= ARTIFACT_COUNT:
            raise ValueError("artifact limit")
        files[path.as_posix()] = base64.b64encode(path.read_bytes()).decode("ascii")
    return files


def client_env(port: int) -> dict[str, str]:
    proxy = f"http://127.0.0.1:{port}"
    return {
        "PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "TMPDIR": "/tmp",
        "XDG_CACHE_HOME": "/tmp/cache", "XDG_CONFIG_HOME": "/tmp/config",
        "XDG_DATA_HOME": "/tmp/data", "XDG_STATE_HOME": "/tmp/state",
        "HTTP_PROXY": proxy, "HTTPS_PROXY": proxy, "NO_PROXY": "127.0.0.1,localhost,::1",
        "OPENCODE_DISABLE_AUTOUPDATE": "true",
        "OPENCODE_DISABLE_LSP_DOWNLOAD": "true",
        "OPENCODE_DISABLE_MODELS_FETCH": "true",
        "DO_NOT_TRACK": "1",
    }


def main(args):
    check_isolation()
    with socket.socket(socket.AF_UNIX) as probe:
        probe.settimeout(2)
        probe.connect(PROXY_SOCKET)
        probe.sendall(b"TIMBA PROBE\n")
        if probe.recv(64) != b"TIMBA READY\n":
            return 72
    if args == ["--probe"]:
        result = subprocess.run(["/opt/timba/opencode", "--version"], env=client_env(1), timeout=8,
                                capture_output=True, check=False)
        if result.returncode or result.stdout.strip() != b"opencode v2.5.1":
            return 72
        print(PROBE_OK)
        return 0
    for path in Path("/seed").iterdir():
        destination = Path(path.name)
        if path.is_dir():
            shutil.copytree(path, destination)
        else:
            shutil.copyfile(path, destination)
    with RelayServer(("127.0.0.1", 0), ProxyRelay) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            process = subprocess.run(["/opt/timba/opencode", *args], env=client_env(server.server_address[1]),
                                     stdin=subprocess.DEVNULL, check=False)
        finally:
            server.shutdown()
    if process.returncode:
        return process.returncode
    print(ARTIFACT_PREFIX + json.dumps(collect_files(), separators=(",", ":")), flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"TIMBA: fallo aislado ({type(error).__name__}).", file=sys.stderr)
        sys.exit(72)
