"""Persist project snapshots and append events in the same SQLite transaction."""

import fcntl
import json
import os
import sqlite3
import stat
from collections.abc import Iterator
from contextlib import closing, contextmanager
from contextvars import ContextVar
from copy import copy
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from time import time
from uuid import UUID, uuid4

from .contracts import (
    ErrorCode, Failure, JsonData, ProjectEvent, ProjectState, RuntimeFailure, Stage, TERMINAL_STAGES,
)
from .identity import Actor, IdentityDenied, IssuedCredential, Role, credential_verifier, identity_name, issue_credential


class ProjectNotFound(LookupError):
    pass


class ProjectConflict(Exception):
    pass


_DATABASE_CREATION = Lock()
_WORKER_PROJECT: ContextVar[tuple[Path, str, str] | None] = ContextVar("worker_project", default=None)
_OWNER_FILTER = "owner_id IS ? AND (? IS NOT NULL OR NOT EXISTS (SELECT 1 FROM identities))"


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
        self.actor: Actor | None = None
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
                CREATE TABLE IF NOT EXISTS local_build_inferences (
                    project_id TEXT NOT NULL REFERENCES projects(id),
                    operation_id TEXT NOT NULL,
                    expires_at REAL NOT NULL,
                    fingerprint TEXT NOT NULL,
                    result TEXT,
                    PRIMARY KEY (project_id, operation_id)
                );
            """)
        self._migrate_identity()

    def _migrate_identity(self) -> None:
        with self._write() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS identities (
                    id TEXT PRIMARY KEY NOT NULL,
                    name TEXT UNIQUE NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('operator', 'admin')),
                    verifier BLOB UNIQUE CHECK (verifier IS NULL OR length(verifier) = 32)
                )
            """)
            columns = {row[1] for row in db.execute("PRAGMA table_info(projects)")}
            if "owner_id" not in columns:
                db.execute("ALTER TABLE projects ADD COLUMN owner_id TEXT REFERENCES identities(id)")
            db.execute("CREATE INDEX IF NOT EXISTS projects_owner ON projects(owner_id)")
            db.execute("""
                CREATE TRIGGER IF NOT EXISTS projects_require_owner BEFORE INSERT ON projects
                WHEN NEW.owner_id IS NULL AND EXISTS (SELECT 1 FROM identities)
                BEGIN
                    SELECT RAISE(ABORT, 'El proyecto requiere un propietario autenticado.');
                END
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS identity_audit (
                    sequence INTEGER PRIMARY KEY,
                    recorded_at TEXT NOT NULL,
                    actor_id TEXT NOT NULL REFERENCES identities(id),
                    action TEXT NOT NULL,
                    subject_id TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS validation_plans (
                    project_id TEXT PRIMARY KEY NOT NULL REFERENCES projects(id),
                    document TEXT NOT NULL
                )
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
    def _require_local(db: sqlite3.Connection) -> None:
        if db.execute("SELECT 1 FROM identities LIMIT 1").fetchone() is not None:
            raise IdentityDenied("Esta base requiere el perfil multiuser.")

    def require_local(self) -> None:
        with closing(self._connect()) as db:
            self._require_local(db)

    def authenticate(self, token: str) -> Actor:
        verifier = credential_verifier(token)
        if verifier is not None:
            with closing(self._connect()) as db:
                row = db.execute("SELECT id, name, role FROM identities WHERE verifier = ?", (verifier,)).fetchone()
            if row is not None:
                return Actor(UUID(row[0]), row[1], Role(row[2]), verifier)
        raise IdentityDenied("Introduce un token individual válido.")

    @staticmethod
    def _verified_actor(db: sqlite3.Connection, actor: Actor) -> Actor:
        row = db.execute(
            "SELECT name, role FROM identities WHERE id = ? AND verifier = ?", (str(actor.user_id), actor.verifier),
        ).fetchone()
        if row is None:
            raise IdentityDenied("Introduce un token individual válido.")
        return Actor(actor.user_id, row[0], Role(row[1]), actor.verifier)

    @classmethod
    def _require_admin(cls, db: sqlite3.Connection, actor: Actor) -> None:
        if cls._verified_actor(db, actor).role is not Role.ADMIN:
            raise IdentityDenied("La operación requiere una identidad administradora.")

    def for_actor(self, actor: Actor) -> "SQLiteStore":
        scoped = copy(self)
        with closing(self._connect()) as db:
            scoped.actor = self._verified_actor(db, actor)
        return scoped

    @staticmethod
    def _audit(db: sqlite3.Connection, actor: UUID, action: str, subject: UUID) -> None:
        db.execute(
            "INSERT INTO identity_audit (recorded_at, actor_id, action, subject_id) VALUES (?, ?, ?, ?)",
            (datetime.now(UTC).isoformat(), str(actor), action, str(subject)),
        )

    @classmethod
    def _create_identity(
        cls, db: sqlite3.Connection, name: str, role: Role, manager: UUID | None = None,
    ) -> IssuedCredential:
        credential = issue_credential(uuid4(), identity_name(name), role)
        actor = credential.actor
        if db.execute("SELECT 1 FROM identities WHERE name = ?", (actor.name,)).fetchone():
            raise ValueError("El nombre de usuario ya existe.")
        db.execute(
            "INSERT INTO identities (id, name, role, verifier) VALUES (?, ?, ?, ?)",
            (str(actor.user_id), actor.name, actor.role, actor.verifier),
        )
        cls._audit(db, manager or actor.user_id, "identity_created", actor.user_id)
        return credential

    def bootstrap_admin(self, name: str) -> IssuedCredential:
        with self._write() as db:
            self._require_local(db)
            return self._create_identity(db, name, Role.ADMIN)

    def create_identity(self, actor: Actor, name: str, role: Role | str = Role.OPERATOR) -> IssuedCredential:
        with self._write() as db:
            self._require_admin(db, actor)
            return self._create_identity(db, name, Role(role), actor.user_id)

    def rotate_identity(self, actor: Actor, user_id: UUID) -> IssuedCredential:
        with self._write() as db:
            self._require_admin(db, actor)
            row = db.execute("SELECT name, role FROM identities WHERE id = ?", (str(user_id),)).fetchone()
            if row is None:
                raise ValueError("Identidad desconocida.")
            credential = issue_credential(user_id, row[0], Role(row[1]))
            db.execute("UPDATE identities SET verifier = ? WHERE id = ?", (credential.actor.verifier, str(user_id)))
            self._audit(db, actor.user_id, "credential_rotated", user_id)
            return credential

    def revoke_identity(self, actor: Actor, user_id: UUID) -> None:
        with self._write() as db:
            self._require_admin(db, actor)
            if user_id == actor.user_id:
                raise ValueError("Otra identidad administradora debe revocar esta credencial.")
            result = db.execute("UPDATE identities SET verifier = NULL WHERE id = ?", (str(user_id),))
            if result.rowcount == 0:
                raise ValueError("Identidad desconocida.")
            self._audit(db, actor.user_id, "credential_revoked", user_id)

    def legacy_projects(self, actor: Actor) -> list[UUID]:
        with self._write() as db:
            self._require_admin(db, actor)
            return [UUID(row[0]) for row in db.execute("SELECT id FROM projects WHERE owner_id IS NULL ORDER BY rowid")]

    def assign_legacy(self, actor: Actor, project_id: UUID, owner_id: UUID) -> None:
        with self._write() as db:
            self._require_admin(db, actor)
            if not db.execute("SELECT 1 FROM identities WHERE id = ?", (str(owner_id),)).fetchone():
                raise ValueError("Identidad desconocida.")
            result = db.execute(
                "UPDATE projects SET owner_id = ? WHERE id = ? AND owner_id IS NULL", (str(owner_id), str(project_id)),
            )
            if result.rowcount == 0:
                raise ProjectNotFound("Proyecto histórico sin asignar no encontrado.")
            self._audit(db, actor.user_id, "legacy_project_assigned", project_id)

    def _scope_owner(self, db: sqlite3.Connection, project_id: UUID | None = None) -> str | None:
        worker = _WORKER_PROJECT.get()
        if worker is not None:
            path, authorized_project, owner = worker
            if (self.path, str(project_id)) != (path, authorized_project) or (
                self.actor is not None and str(self.actor.user_id) != owner
            ):
                raise ProjectNotFound("Proyecto no encontrado.")
            return owner
        if self.actor is None:
            return None
        return str(self._verified_actor(db, self.actor).user_id)

    def _get(self, db: sqlite3.Connection, project_id: UUID) -> ProjectState:
        owner = self._scope_owner(db, project_id)
        row = db.execute(
            f"SELECT document FROM projects WHERE id = ? AND {_OWNER_FILTER}",  # Fixed SQL, bound parameters.
            (str(project_id), owner, owner),
        ).fetchone()
        if row is None:
            raise ProjectNotFound("Proyecto no encontrado.")
        return ProjectState.model_validate_json(row[0])

    @contextmanager
    def _worker_scope(self, project_id: UUID) -> Iterator[None]:
        """Let trusted runtime ports use their own store for this authorized project."""
        self.get(project_id)
        scope = (self.path, str(project_id), str(self.actor.user_id)) if self.actor else None
        token = _WORKER_PROJECT.set(scope)
        try:
            yield
        finally:
            _WORKER_PROJECT.reset(token)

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
            owner = self._scope_owner(db)
            if owner is None:
                self._require_local(db)
            db.execute(
                "INSERT INTO projects (id, document, owner_id) VALUES (?, ?, ?)",
                (str(state.id), state.model_dump_json(), owner),
            )
            self._append(db, state, "project_created", {})
            if self.actor:
                self._audit(db, self.actor.user_id, "project_created", state.id)
        return state

    def get(self, project_id: UUID) -> ProjectState:
        with closing(self._connect()) as db:
            return self._get(db, project_id)

    def list_projects(self, *, limit: int = 100) -> list[ProjectState]:
        with closing(self._connect()) as db:
            owner = self._scope_owner(db)
            rows = db.execute(
                f"SELECT document FROM projects WHERE {_OWNER_FILTER} ORDER BY rowid DESC LIMIT ?",
                (owner, owner, limit),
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

    @staticmethod
    def _validation_plan(db: sqlite3.Connection, project_id: UUID) -> JsonData | None:
        row = db.execute("SELECT document FROM validation_plans WHERE project_id = ?", (str(project_id),)).fetchone()
        return json.loads(row[0]) if row else None

    def get_validation_plan(self, project_id: UUID) -> JsonData | None:
        with closing(self._connect()) as db:
            self._get(db, project_id)
            return self._validation_plan(db, project_id)

    def freeze_validation_plan(self, project_id: UUID, document: JsonData) -> JsonData:
        with self._write() as db:
            self._get(db, project_id)
            db.execute(
                "INSERT OR IGNORE INTO validation_plans (project_id, document) VALUES (?, ?)",
                (str(project_id), json.dumps(document, allow_nan=False)),
            )
            frozen = self._validation_plan(db, project_id)
            if frozen is None:
                raise ProjectConflict("No se pudo fijar el plan de aceptación.")
            return frozen

    def reserve_local_inference(
        self, project_id: UUID, operation_id: UUID, fingerprint: str, limit: int, seconds: int,
    ) -> tuple[float, str | None]:
        """Debit one call before inference, including calls interrupted by a process restart."""
        with self._write() as db:
            state = self._get(db, project_id)
            if state.stage == Stage.CANCELLED:
                raise RuntimeFailure(Failure(code=ErrorCode.CANCELLED, message="Construcción cancelada."))
            if state.stage not in (Stage.BUILDING, Stage.REPAIRING):
                raise RuntimeFailure(Failure(code=ErrorCode.INVALID_INPUT, message="Construcción no autorizada."))
            previous = db.execute(
                "SELECT operation_id, expires_at, fingerprint, result FROM local_build_inferences WHERE project_id = ?",
                (str(project_id),),
            ).fetchall()
            now = time()
            expiry = min((row[1] for row in previous), default=now + seconds)
            if expiry <= now:
                raise RuntimeFailure(Failure(code=ErrorCode.TIMEOUT, message="Plazo global de construcción agotado."))
            for recorded_id, _, recorded_fingerprint, result in previous:
                if recorded_id != str(operation_id):
                    continue
                if recorded_fingerprint != fingerprint:
                    raise RuntimeFailure(Failure(code=ErrorCode.INVALID_INPUT, message="El paso local cambió al reanudar."))
                if result is None:
                    raise RuntimeFailure(Failure(
                        code=ErrorCode.EXECUTION_FAILED, message="Operación ya consumida sin una respuesta recuperable.",
                    ))
                return expiry, result
            if len(previous) >= limit:
                raise RuntimeFailure(Failure(
                    code=ErrorCode.EXECUTION_FAILED, message="Presupuesto de inferencias agotado.",
                ))
            db.execute(
                "INSERT INTO local_build_inferences (project_id, operation_id, expires_at, fingerprint) VALUES (?, ?, ?, ?)",
                (str(project_id), str(operation_id), expiry, fingerprint),
            )
            return expiry, None

    def record_local_inference(self, project_id: UUID, operation_id: UUID, result: str) -> None:
        with self._write() as db:
            state = self._get(db, project_id)
            if state.stage == Stage.CANCELLED:
                raise RuntimeFailure(Failure(code=ErrorCode.CANCELLED, message="Construcción cancelada."))
            update = db.execute(
                """UPDATE local_build_inferences SET result = ?
                   WHERE project_id = ? AND operation_id = ? AND result IS NULL""",
                (result, str(project_id), str(operation_id)),
            )
            if update.rowcount != 1:
                raise ProjectConflict("La respuesta local no corresponde a una inferencia reservada.")

    def audit_download(self, project_id: UUID) -> None:
        if self.actor is not None:
            with self._write() as db:
                self._get(db, project_id)
                self._audit(db, self.actor.user_id, "artifact_downloaded", project_id)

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
            if self.actor:
                self._audit(db, self.actor.user_id, "execution_requested", project_id)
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
            if self.actor:
                self._audit(db, self.actor.user_id, "project_cancelled", project_id)
            return self._advance(
                db, state, Stage.CANCELLED, "project_cancelled", {},
                {"error": Failure(code=ErrorCode.CANCELLED, message="Proyecto cancelado.")},
            )

    @contextmanager
    def execution(self, project_id: UUID) -> Iterator[bool]:
        """Serialize workers on the same host without holding a database transaction."""
        if self.actor is not None or _WORKER_PROJECT.get() is not None:
            self.get(project_id)
        else:
            self.require_local()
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
