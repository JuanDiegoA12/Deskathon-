"""Persist project snapshots and append events in the same SQLite transaction."""

import fcntl
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from .contracts import (
    ErrorCode, Failure, JsonData, ProjectEvent, ProjectState, Stage, TERMINAL_STAGES,
)


class ProjectNotFound(LookupError):
    pass


class ProjectConflict(Exception):
    pass


class SQLiteStore:
    def __init__(self, path: str | Path):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_dir = self.path.with_name(f"{self.path.name}.locks")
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
        self.lock_dir.mkdir(exist_ok=True)
        with (self.lock_dir / f"{project_id}.lock").open("a+b") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
            else:
                try:
                    yield True
                finally:
                    fcntl.flock(lock, fcntl.LOCK_UN)
