"""Reserve the demo's local port before running its infrastructure checks."""

import errno
import os
from pathlib import Path
import stat
import tempfile
import socket


def reserve_listener(port: int = 8000) -> socket.socket:
    try:
        return socket.create_server(("127.0.0.1", port))
    except OSError as exc:
        if exc.errno != errno.EADDRINUSE:
            raise
        raise SystemExit(
            f"El puerto 127.0.0.1:{port} está ocupado. Si tienes Timba abierto, "
            "usa esa instancia o cierra su terminal con Ctrl+C antes de volver a iniciar."
        ) from None


def prepare_workspace(home: Path, *, persistent: bool) -> Path:
    if not persistent:
        return Path(tempfile.mkdtemp(prefix="timba-fase6-", dir=home)).resolve()
    directory = home / "timba-biblioteca"
    directory.mkdir(mode=0o700, exist_ok=True)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise SystemExit("La biblioteca de Timba requiere un directorio privado del usuario.")
    return directory
