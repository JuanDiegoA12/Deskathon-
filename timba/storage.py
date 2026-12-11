"""Persist project snapshots and append events in the same SQLite transaction."""

import fcntl
import json
import os
import sqlite3
import stat
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from uuid import UUID, uuid4

from .contracts import (
    ErrorCode, Failure, JsonData, ProjectEvent, ProjectState, Stage, TERMINAL_STAGES,
)


class ProjectNotFound(LookupError):
    pass


class ProjectConflict(Exception):
    pass


_DATABASE_CREATION = Lock()


def _prepare_database(path: Path) -> None:
    # Closing a separate descriptor for an existing SQLite file would release
    # POSIX locks held by other connections to that file in this process.
    with _DATABASE_CREATION:
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid():
            raise PermissionError("La base debe ser un archivo regular del usuario del servicio.")
        if stat.S_IMODE(info.st_mode) != 0o600:
            path.chmod(0o600, follow_symlinks=False)


@contextmanager
def _private_lock_file(name: str, directory: int) -> Iterator[int]:
    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(name, flags, 0o600, dir_fd=directory)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid():
            raise PermissionError("El bloqueo debe ser un archivo regular del usuario del servicio.")
        if stat.S_IMODE(info.st_mode) != 0o600:
            os.fchmod(fd, 0o600)
        yield fd
    finally:
        os.close(fd)


class SQLiteStore:
    def __init__(self, path: str | Path):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_dir = self.path.with_name(f"{self.path.name}.locks")
        _prepare_database(self.path)
        with closing(self._connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    document TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events (
                    project_id TEXT NOT NULL REFERENCES projects(id),
                    sequence INTEGER NOT NULL,
                    document TEXT NOT NULL,
                    PRIMARY KEY (project_id, sequence)
                );
                CREATE TABLE IF NOT EXISTS execution_requests (
                    project_id TEXT PRIMARY KEY REFERENCES projects(id),
                    settings TEXT NOT NULL
                );
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=5)
        db.execute("PRAGMA foreign_keys = ON")
        return db

    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    @staticmethod
    def _get(db: sqlite3.Connection, project_id: UUID) -> ProjectState:
        row = db.execute("SELECT document FROM projects WHERE id = ?", (str(project_id),)).fetchone()
        if row is None:
            raise ProjectNotFound(f"Proyecto desconocido: {project_id}")
        return ProjectState.model_validate_json(row[0])

    @staticmethod
    def _append(db: sqlite3.Connection, state: ProjectState, kind: str, data: JsonData) -> None:
        event = ProjectEvent(
            project_id=state.id,
            sequence=state.revision,
            recorded_at=state.updated_at,
            kind=kind,
            stage=state.stage,
            data=data,
        )
        db.execute(
            "INSERT INTO events (project_id, sequence, document) VALUES (?, ?, ?)",
            (str(state.id), state.revision, event.model_dump_json()),
        )

    def create(self, brief: str) -> ProjectState:
        now = datetime.now(UTC)
        state = ProjectState(id=uuid4(), brief=brief, created_at=now, updated_at=now)
        with self._write() as db:
            db.execute(
                "INSERT INTO projects (id, document) VALUES (?, ?)",
                (str(state.id), state.model_dump_json()),
            )
            self._append(db, state, "project_created", {})
        return state

    def get(self, project_id: UUID) -> ProjectState:
        with closing(self._connect()) as db:
            return self._get(db, project_id)

    def list_projects(self, *, limit: int = 100) -> list[ProjectState]:
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT document FROM projects ORDER BY rowid DESC LIMIT ?", (limit,),
            ).fetchall()
        return [ProjectState.model_validate_json(row[0]) for row in rows]

    @staticmethod
    def _execution_settings(db: sqlite3.Connection, project_id: UUID) -> JsonData | None:
        row = db.execute(
            "SELECT settings FROM execution_requests WHERE project_id = ?", (str(project_id),),
        ).fetchone()
        return json.loads(row[0]) if row else None

    def get_execution(self, project_id: UUID) -> JsonData | None:
        with closing(self._connect()) as db:
            self._get(db, project_id)
            return self._execution_settings(db, project_id)

    def reserve_execution(self, project_id: UUID, settings: JsonData) -> ProjectState:
        with self._write() as db:
            state = self._get(db, project_id)
            if state.stage in TERMINAL_STAGES:
                raise ProjectConflict("El proyecto ya tiene un estado terminal.")
            previous = self._execution_settings(db, project_id)
            if previous is not None:
                if previous != settings:
                    raise ProjectConflict("El permiso y los recursos quedan fijos para esta ejecución.")
                return state
            if state.stage != Stage.QUEUED:
                raise ProjectConflict("El proyecto debe reanudarse con su composición anterior.")
            db.execute(
                "INSERT INTO execution_requests (project_id, settings) VALUES (?, ?)",
                (str(project_id), json.dumps(settings, allow_nan=False)),
            )
            return self._advance(db, state, Stage.QUEUED, "execution_requested", {}, {})

    def events(self, project_id: UUID, *, after: int = -1, limit: int = 100) -> list[ProjectEvent]:
        if after < -1 or not 1 <= limit <= 1000:
            raise ValueError("Usa after >= -1 y un límite de 1 a 1000.")
        with closing(self._connect()) as db:
            self._get(db, project_id)
            rows = db.execute(
                """SELECT document FROM events
                   WHERE project_id = ? AND sequence > ? ORDER BY sequence LIMIT ?""",
                (str(project_id), after, limit),
            ).fetchall()
        return [ProjectEvent.model_validate_json(row[0]) for row in rows]

    def _advance(
        self,
        db: sqlite3.Connection,
        state: ProjectState,
        stage: Stage,
        kind: str,
        data: JsonData,
        changes: dict,
    ) -> ProjectState:
        updated = ProjectState.model_validate({
            **state.model_dump(),
            **changes,
            "stage": stage,
            "revision": state.revision + 1,
            "updated_at": datetime.now(UTC),
        })
        db.execute("UPDATE projects SET document = ? WHERE id = ?", (updated.model_dump_json(), str(state.id)))
        self._append(db, updated, kind, data)
        return updated

    def transition(
        self,
        expected: ProjectState,
        stage: Stage,
        kind: str,
        *,
        data: JsonData | None = None,
        changes: dict | None = None,
    ) -> ProjectState:
        with self._write() as db:
            current = self._get(db, expected.id)
            if current.revision != expected.revision or current.stage in TERMINAL_STAGES:
                raise ProjectConflict("El proyecto cambió antes de registrar la transición.")
            return self._advance(db, current, stage, kind, data or {}, changes or {})

    def cancel(self, project_id: UUID) -> ProjectState:
        with self._write() as db:
            state = self._get(db, project_id)
            if state.stage == Stage.CANCELLED:
                return state
            if state.stage in TERMINAL_STAGES:
                raise ProjectConflict("El proyecto ya tiene un resultado terminal.")
            return self._advance(
                db, state, Stage.CANCELLED, "project_cancelled", {},
                {"error": Failure(code=ErrorCode.CANCELLED, message="Proyecto cancelado.")},
            )

    @contextmanager
    def execution(self, project_id: UUID) -> Iterator[bool]:
        """Serialize workers on the same host without holding a database transaction."""
        self.lock_dir.mkdir(mode=0o700, exist_ok=True)
        directory = os.open(self.lock_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            info = os.fstat(directory)
            if info.st_uid != os.geteuid():
                raise PermissionError("El directorio de bloqueos debe pertenecer al usuario del servicio.")
            if stat.S_IMODE(info.st_mode) != 0o700:
                os.fchmod(directory, 0o700)
            with _private_lock_file(f"{project_id}.lock", directory) as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    yield False
                else:
                    yield True
        finally:
            os.close(directory)
