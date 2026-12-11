"""Fail-closed execution in a local, rootless Docker Engine."""

import json
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock
from time import monotonic
from uuid import uuid4

from timba.contracts import ErrorCode, RuntimeFailure
from timba.runtime.artifacts import copy_tree
from timba.runtime.core import acquire, failure, remaining
from timba.runtime.process import run_process

log = logging.getLogger(__name__)
_IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")
_CONTEXT = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}")


@dataclass(frozen=True)
class DockerStatus:
    context: str
    rootless: bool
    limits_available: bool


class DockerSandbox:
    def __init__(
        self, workspace_root: Path, *, image: str, memory_mb: int = 512,
        binary: str = "docker", context: str | None = None, process=run_process,
    ):
        self.root = workspace_root.resolve(strict=True)
        if not self.root.is_dir() or self.root in {Path("/"), Path.home()}:
            raise ValueError("Docker necesita una carpeta exclusiva para artefactos.")
        if not _IMAGE_ID.fullmatch(image) or not 128 <= memory_mb <= 512:
            raise ValueError("Docker requiere un image ID local y entre 128 y 512 MB.")
        self.image = image
        self.memory_mb = memory_mb
        self.binary = binary
        self.context = context or os.getenv("TIMBA_DOCKER_CONTEXT")
        if self.context is not None and not _CONTEXT.fullmatch(self.context):
            raise ValueError("Contexto Docker inválido.")
        self.process = process
        self._slot = Lock()
        self._env = {key: os.environ[key] for key in ("PATH", "HOME", "XDG_CONFIG_HOME") if key in os.environ}

    def _invoke(self, args, timeout, cancel=None):
        return self.process([self.binary, *args], env=self._env, timeout=timeout, cancel=cancel)

    def status(self, timeout: float = 5, cancel: Event | None = None) -> DockerStatus:
        deadline = monotonic() + timeout
        context = self.context
        if context is None:
            result = self._invoke(["context", "show"], remaining(deadline), cancel)
            context = result.stdout.strip()
            if result.exit_code or not _CONTEXT.fullmatch(context):
                raise failure(ErrorCode.UNAVAILABLE, "No se pudo consultar el contexto de Docker.")
        endpoint = self._invoke(
            ["context", "inspect", "--format", "{{.Endpoints.docker.Host}}", context],
            remaining(deadline), cancel,
        )
        # Remote contexts bypass the local filesystem and rootless ownership checks.
        if endpoint.exit_code or endpoint.stdout.strip() != f"unix:///run/user/{os.getuid()}/docker.sock":
            raise failure(ErrorCode.UNAVAILABLE, "Selecciona el contexto local de Docker rootless.")
        result = self._invoke(["--context", context, "info", "--format", "{{json .}}"], remaining(deadline), cancel)
        if result.exit_code:
            raise failure(ErrorCode.UNAVAILABLE, "No se pudo acceder al daemon de Docker.")
        try:
            data = json.loads(result.stdout)
            security = data["SecurityOptions"]
            rootless = "name=rootless" in security
            limited = (
                rootless and "name=seccomp,profile=builtin" in security
                and str(data.get("CgroupVersion")) == "2" and data.get("CgroupDriver") == "systemd"
                and all(data.get(key) is True for key in ("MemoryLimit", "PidsLimit", "CpuCfsQuota", "SwapLimit"))
            )
        except (KeyError, TypeError, ValueError, AttributeError):
            raise failure(ErrorCode.INVALID_OUTPUT, "Docker no informó sus capacidades.") from None
        return DockerStatus(context, rootless, limited)

    def _workspace(self, workspace: Path) -> Path:
        try:
            source = workspace.absolute()
            resolved = source.resolve(strict=True)
        except (OSError, RuntimeError):
            raise failure(ErrorCode.INVALID_INPUT, "El workspace no es accesible.") from None
        if (source != resolved or not resolved.is_dir() or resolved == self.root
                or not resolved.is_relative_to(self.root)
                or any(char in str(resolved) for char in (",", '"', "\n", "\r"))):
            raise failure(ErrorCode.INVALID_INPUT, "Docker requiere un workspace autorizado sin enlaces.")
        return resolved

    def command(self, name: str, workspace: Path, args: list[str]) -> list[str]:
        workspace = self._workspace(workspace)
        if not args or any(not isinstance(arg, str) or "\0" in arg for arg in args):
            raise failure(ErrorCode.INVALID_INPUT, "El comando aislado debe contener argumentos válidos.")
        return [
            "run", "--rm", "--init", "--name", name, "--pull", "never",
            "--network", "none", "--ipc", "private", "--cgroupns", "private", "--cpus", "1", "--memory", f"{self.memory_mb}m", "--memory-swap",
            f"{self.memory_mb}m", "--pids-limit", "64", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges=true", "--user", "65534:65534", "--read-only",
            "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=32m,mode=1777",
            "--mount", f"type=bind,source={workspace},target=/workspace,readonly",
            "--log-driver", "none", "--shm-size", "16m",
            "--env", "PYTHONDONTWRITEBYTECODE=1", "--workdir", "/workspace",
            "--entrypoint", args[0], self.image, *args[1:],
        ]

    def run(self, workspace: Path, args: list[str], timeout: float, cancel: Event | None = None):
        deadline = monotonic() + timeout
        workspace = self._workspace(workspace)
        acquire(self._slot, deadline, cancel)
        try:
            status = self.status(min(5, remaining(deadline)), cancel)
            if not status.rootless or not status.limits_available:
                raise failure(ErrorCode.UNAVAILABLE, "Docker rootless no puede aplicar los límites del sandbox.")
            self._check_image(status.context, remaining(deadline), cancel)
            try:
                with TemporaryDirectory(dir=self.root, prefix=".docker-") as directory:
                    snapshot = Path(directory)
                    copy_tree(workspace, snapshot, readable=True)
                    return self._run_snapshot(status.context, snapshot, args, deadline, cancel)
            except OSError:
                raise failure(ErrorCode.EXECUTION_FAILED, "No se pudo preparar el workspace aislado.") from None
        finally:
            self._slot.release()

    def _check_image(self, context, timeout, cancel):
        result = self._invoke(
            ["--context", context, "image", "inspect", "--format", "{{json .Config.Volumes}}", self.image],
            timeout, cancel,
        )
        if result.exit_code:
            raise failure(ErrorCode.UNAVAILABLE, "La imagen aprobada no está disponible localmente.")
        try:
            volumes = json.loads(result.stdout)
        except ValueError:
            raise failure(ErrorCode.INVALID_OUTPUT, "Docker no informó los volúmenes de la imagen.") from None
        if volumes not in (None, {}):
            raise failure(ErrorCode.UNAVAILABLE, "La imagen declara volúmenes de escritura implícitos.")

    def _run_snapshot(self, context, snapshot, args, deadline, cancel):
        name = f"timba-{uuid4().hex}"
        return self._run_container(context, name, self.command(name, snapshot, args), deadline, cancel)

    def _run_container(self, context, name, command, deadline, cancel):
        prefix = ["--context", context]
        try:
            result = self._invoke([*prefix, *command], remaining(deadline), cancel)
            if result.exit_code == 125:
                raise failure(ErrorCode.EXECUTION_FAILED, "Docker rechazó la configuración o no encontró la imagen local.")
            return result
        finally:
            try:
                cleanup = self._invoke([*prefix, "rm", "--force", name], 4)
                if cleanup.exit_code and "No such container" not in cleanup.stderr:
                    raise failure(ErrorCode.EXECUTION_FAILED, "No se confirmó la limpieza del contenedor.")
            except RuntimeFailure:
                log.error("docker_cleanup_unconfirmed context=%s container=%s", context, name)
                raise
