"""Bounded subprocess I/O for trusted command-line adapters."""

import os
import selectors
import signal
import subprocess
from dataclasses import dataclass
from threading import Event
from time import monotonic

from timba.contracts import ErrorCode
from timba.runtime.core import failure, remaining


@dataclass(frozen=True)
class ProcessResult:
    exit_code: int
    stdout: str
    stderr: str


def run_process(args, *, timeout, cwd=None, env=None, cancel: Event | None = None):
    deadline = monotonic() + timeout
    if cancel is not None and cancel.is_set():
        raise failure(ErrorCode.CANCELLED, "Ejecución cancelada.")
    try:
        process = subprocess.Popen(
            args, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
        )
    except OSError:
        raise failure(ErrorCode.UNAVAILABLE, "No se pudo iniciar el ejecutable requerido.") from None
    output = {"stdout": bytearray(), "stderr": bytearray()}
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ, "stdout")
            selector.register(process.stderr, selectors.EVENT_READ, "stderr")
            while selector.get_map() or process.poll() is None:
                if cancel is not None and cancel.is_set():
                    raise failure(ErrorCode.CANCELLED, "Ejecución cancelada.")
                for stream, _ in selector.select(min(0.1, remaining(deadline))):
                    chunk = os.read(stream.fd, 65536)
                    if not chunk:
                        selector.unregister(stream.fileobj)
                        continue
                    output[stream.data].extend(chunk)
                    if len(output[stream.data]) > 2 * 1024 * 1024:
                        raise failure(ErrorCode.INVALID_OUTPUT, "La salida del proceso supera el límite.")
        return ProcessResult(
            process.wait(), output["stdout"].decode(errors="replace"), output["stderr"].decode(errors="replace"),
        )
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.stdout.close()
        process.stderr.close()
        process.wait()
