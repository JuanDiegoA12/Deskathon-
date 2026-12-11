"""Private workspace storage and validation for opaque artifact references."""

import shutil
import stat
from pathlib import Path, PurePosixPath
from uuid import UUID

from timba.contracts import ErrorCode
from timba.runtime.core import failure

_MAX_FILE = 2 * 1024 * 1024
_MAX_TOTAL = 16 * 1024 * 1024
_MAX_ENTRIES = 500


def safe_path(root: Path, relative: str) -> Path:
    path = PurePosixPath(relative)
    if (not path.parts or path.is_absolute() or ".." in path.parts
            or "\\" in relative or any(ord(char) < 32 for char in relative)):
        raise failure(ErrorCode.INVALID_INPUT, "La ruta del artefacto no es relativa al workspace.")
    current = root
    for part in path.parts:
        current /= part
        if current.is_symlink() or part in {".git", ".ssh", ".aws", ".netrc"} or part.startswith(".env"):
            raise failure(ErrorCode.INVALID_INPUT, "La ruta contiene un enlace o archivo reservado.")
    return current


def artifact_files(root: Path) -> list[Path]:
    files: list[Path] = []
    total = 0
    visited = 0
    pending = [root]
    try:
        while pending:
            for path in pending.pop().iterdir():
                visited += 1
                if visited > _MAX_ENTRIES:
                    raise failure(ErrorCode.INVALID_OUTPUT, "El artefacto supera el número permitido de entradas.")
                safe_path(root, path.relative_to(root).as_posix())
                info = path.lstat()
                if stat.S_ISDIR(info.st_mode):
                    pending.append(path)
                    continue
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise failure(ErrorCode.INVALID_INPUT, "El artefacto contiene una entrada de archivo no permitida.")
                total += info.st_size
                if info.st_size > _MAX_FILE or total > _MAX_TOTAL:
                    raise failure(ErrorCode.INVALID_OUTPUT, "El artefacto supera el tamaño permitido.")
                files.append(path)
    except (OSError, ValueError):
        raise failure(ErrorCode.INVALID_INPUT, "No se pudieron leer los archivos del artefacto.") from None
    return sorted(files)


def copy_tree(source: Path, target: Path, *, readable: bool = False) -> None:
    """Copy only approved regular files, with permissions assigned by the runtime."""
    for source_path in artifact_files(source):
        path = target / source_path.relative_to(source)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            raise failure(ErrorCode.INVALID_INPUT, "Las referencias previas contienen rutas duplicadas.")
        shutil.copyfile(source_path, path)
        if readable:
            path.chmod(0o644)
            directory = path.parent
            while directory != target:
                directory.chmod(0o755)
                directory = directory.parent
    if readable:
        target.chmod(0o755)


class ArtifactStore:
    """Use a runtime-owned directory without unrelated files or secrets."""

    def __init__(self, root: Path):
        self.root = root.resolve(strict=True)
        if not self.root.is_dir() or self.root in {Path.home(), Path("/")}:
            raise ValueError("Se requiere una carpeta exclusiva para artefactos.")

    def project(self, project_id: UUID) -> Path:
        return safe_path(self.root, str(project_id))

    def resolve(self, project_id: UUID, ref: str) -> Path:
        try:
            if str(UUID(ref)) != ref:
                raise ValueError
        except ValueError:
            raise failure(ErrorCode.INVALID_INPUT, "Referencia de artefacto inválida.") from None
        path = safe_path(self.root, f"{project_id}/{ref}")
        if not path.is_dir():
            raise failure(ErrorCode.INVALID_INPUT, "No existe el artefacto en este proyecto.")
        return path
