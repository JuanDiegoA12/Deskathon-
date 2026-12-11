"""Download ZIPs from the approved artifact workspace for each project."""

import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import UUID
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from timba.contracts import AgentRole, RuntimeFailure, Stage
from timba.runtime.artifacts import ArtifactStore, artifact_files
from timba.runtime.core import has_known_secret
from timba.storage import ProjectNotFound, SQLiteStore
from timba.web_runtime import ArtifactDownload

_MAX_FILE_BYTES = 2 * 1024 * 1024
_MAX_ARTIFACT_BYTES = 16 * 1024 * 1024
_DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
_FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK


@contextmanager
def _open_directories(path: Path, parent_fd: int | None = None) -> Iterator[int]:
    """Open every component without following links, starting at a trusted descriptor."""
    initial = path.anchor or "."
    parts = path.parts[1:] if path.is_absolute() else path.parts
    directory_fd = os.open(initial, _DIRECTORY_FLAGS, dir_fd=parent_fd)
    try:
        for part in parts:
            next_fd = os.open(part, _DIRECTORY_FLAGS, dir_fd=directory_fd)
            os.close(directory_fd)
            directory_fd = next_fd
        yield directory_fd
    finally:
        os.close(directory_fd)


def _read_file(root_fd: int, relative: Path, limit: int) -> bytes:
    with _open_directories(relative.parent, root_fd) as directory_fd:
        fd = os.open(relative.name, _FILE_FLAGS, dir_fd=directory_fd)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
                raise ValueError("El archivo ya no cumple las condiciones de descarga.")
            content = stream.read(limit + 1)
            if len(content) > limit:
                raise ValueError("El contenido supera el tamaño permitido.")
            return content


def artifact_zip(directory: Path) -> bytes:
    """Package bounded, regular files using stable ZIP metadata."""
    files = artifact_files(directory)
    buffer = BytesIO()
    remaining = _MAX_ARTIFACT_BYTES
    with _open_directories(directory) as root_fd, ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        for path in files:
            relative = path.relative_to(directory)
            name = relative.as_posix()
            if ":" in name or has_known_secret(name):
                raise ValueError("El nombre del archivo no cumple las condiciones de descarga.")
            content = _read_file(root_fd, relative, min(remaining, _MAX_FILE_BYTES))
            if has_known_secret(content.decode(errors="ignore")):
                raise ValueError("El artefacto contiene una posible credencial.")
            remaining -= len(content)
            archive.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)
    if buffer.tell() > _MAX_ARTIFACT_BYTES:
        raise ValueError("El ZIP supera el tamaño permitido.")
    return buffer.getvalue()


class ApprovedArtifactResolver:
    def __init__(self, store: SQLiteStore, artifacts: ArtifactStore):
        self._store = store
        self._artifacts = artifacts

    def __call__(self, project_id: UUID, ref: str) -> ArtifactDownload | None:
        try:
            project = self._store.get(project_id)
            if project.stage != Stage.COMPLETED or ref not in project.accepted_artifacts:
                return None

            content = artifact_zip(self._artifacts.resolve(project_id, ref))
            validation = project.results[AgentRole.VALIDATOR].validation
            if validation is not None and validation.security is not None:
                if validation.security.artifact_digests.get(ref) != sha256(content).hexdigest():
                    return None
        except (OSError, ProjectNotFound, RuntimeFailure, ValueError):
            return None

        return ArtifactDownload(filename=f"artefacto-{ref}.zip", content=content)
