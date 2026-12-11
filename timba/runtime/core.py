"""Shared runtime failure, deadline and idempotency handling."""

import json
import re
from collections import OrderedDict
from collections.abc import Callable
from hashlib import sha256
from threading import Event, Lock
from time import monotonic
from typing import TypeVar
from uuid import UUID

from pydantic import BaseModel

from timba.contracts import ErrorCode, Failure, RuntimeFailure

Result = TypeVar("Result", bound=BaseModel)
_SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(sk-(?:proj-)?[\w-]{20,}|gsk_[\w-]{20,}|gh[pousr]_[\w]{20,})\b"
)


def has_known_secret(text: str) -> bool:
    return _SECRET.search(text) is not None


def failure(code: ErrorCode, message: str, retryable: bool = False) -> RuntimeFailure:
    return RuntimeFailure(Failure(code=code, message=message, retryable=retryable))


def remaining(deadline: float) -> float:
    left = deadline - monotonic()
    if left <= 0:
        raise failure(ErrorCode.TIMEOUT, "Tiempo de operación agotado.", True)
    return left


def acquire(lock, deadline: float, cancel: Event | None = None) -> None:
    while True:
        if cancel is not None and cancel.is_set():
            raise failure(ErrorCode.CANCELLED, "Operación cancelada.")
        available = remaining(deadline)
        if lock.acquire(timeout=min(available, 0.1) if cancel is not None else available):
            return


class Operations:
    """Serialize calls and replay recent successful results within one process."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._entries = OrderedDict()

    def run(
        self, request: BaseModel, operation_id: UUID, deadline: float,
        execute: Callable[[], Result], cancel: Event | None = None,
    ) -> Result:
        canonical = json.dumps(request.model_dump(mode="json"), sort_keys=True, allow_nan=False)
        digest = sha256(canonical.encode()).digest()
        acquire(self._lock, deadline, cancel)
        try:
            previous = self._entries.get(operation_id)
            if previous is not None:
                if previous[0] != digest:
                    raise failure(ErrorCode.INVALID_INPUT, "El identificador de operación ya está en uso.")
                self._entries.move_to_end(operation_id)
                return previous[1].model_copy(deep=True)
            result = execute()
            self._entries[operation_id] = (digest, result.model_copy(deep=True))
            if len(self._entries) > 64:
                self._entries.popitem(last=False)
            return result
        finally:
            self._lock.release()
