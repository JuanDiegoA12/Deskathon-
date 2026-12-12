"""Reserve the demo's local port before running its infrastructure checks."""

import errno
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
