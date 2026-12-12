"""File exchange between Deska MCP and the local Timba project store."""

import argparse
import json
import re
import sqlite3
import sys
from collections.abc import Sequence
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal, Protocol
from uuid import UUID, uuid4

from pydantic import Field, field_validator

from timba.api import default_database_path
from timba.contracts import AgentRole, Contract, ProjectEvent, ProjectState, Stage, Text
from timba.runtime.models import Usage
from timba.security import CREDENTIALS
from timba.storage import ProjectConflict, ProjectNotFound, SQLiteStore

_PUBLIC_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9. :_/-]{0,119}")
_OPAQUE_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,159}")
_LIMIT = 256 * 1024
_EVENT_LIMIT = 25


class DeskaRequest(Contract):
    request_id: UUID
    brief: Annotated[Text, Field(max_length=1200)]
    public: Literal[True]

    @field_validator("public", mode="before")
    @classmethod
    def require_public_confirmation(cls, value):
        if value is not True:
            raise ValueError("Confirma que la solicitud es pública.")
        return value

    @field_validator("brief")
    @classmethod
    def reject_credentials(cls, value: str) -> str:
        if CREDENTIALS.search(value):
            raise ValueError("La solicitud contiene una posible credencial.")
        return value


class DeskaIntake(Protocol):
    def __call__(self, request: DeskaRequest, /) -> ProjectState: ...


class PublicEvent(Contract):
    sequence: Annotated[int, Field(ge=0)]
    stage: Stage
    kind: str


class DeskaSnapshot(Contract):
    schema_version: Literal[1] = Field(1, alias="schema")
    request_id: UUID
    project_id: UUID
    revision: Annotated[int, Field(ge=0)]
    stage: Stage
    events: tuple[PublicEvent, ...]
    accepted_artifacts: tuple[str, ...]
    error_code: str
    checks: tuple[str, ...]
    provider: str
    model: str
    prompt_tokens: int | None
    completion_tokens: int | None
    cost_usd: str | None


class SQLiteDeskaIntake:
    """Own the Deska links in the same database and transaction as core projects."""

    def __init__(self, store: SQLiteStore):
        self.store = store
        with store._write() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS deska_requests (
                    request_id TEXT PRIMARY KEY NOT NULL,
                    project_id TEXT NOT NULL UNIQUE REFERENCES projects(id)
                )
            """)

    @staticmethod
    def _linked_id(db: sqlite3.Connection, request_id: UUID) -> UUID | None:
        row = db.execute("SELECT project_id FROM deska_requests WHERE request_id = ?", (str(request_id),)).fetchone()
        return UUID(row[0]) if row else None

    def __call__(self, request: DeskaRequest, /, *, project_id: UUID | None = None) -> ProjectState:
        with self.store._write() as db:
            linked = self._linked_id(db, request.request_id)
            if linked is not None:
                state = self.store._get(db, linked)
                if (project_id is not None and project_id != linked) or state.brief != request.brief:
                    raise ProjectConflict("La solicitud ya está asociada a otro proyecto o contenido.")
                return state
            if project_id is not None:
                state = self.store._get(db, project_id)
                other_link = db.execute(
                    "SELECT 1 FROM deska_requests WHERE project_id = ?", (str(project_id),),
                ).fetchone()
                if state.brief != request.brief or other_link:
                    raise ProjectConflict("El proyecto indicado tiene otro contenido o ya está asociado.")
            else:
                # SQLiteStore.create() opens its own transaction. Write the initial
                # state here so a crash cannot leave it behind without its link.
                now = datetime.now(UTC)
                state = ProjectState(id=uuid4(), brief=request.brief, created_at=now, updated_at=now)
                db.execute(
                    "INSERT INTO projects (id, document) VALUES (?, ?)",
                    (str(state.id), state.model_dump_json()),
                )
                self.store._append(db, state, "project_created", {})
            db.execute(
                "INSERT INTO deska_requests (request_id, project_id) VALUES (?, ?)",
                (str(request.request_id), str(state.id)),
            )
            return state

    def get(self, request_id: UUID) -> ProjectState:
        with closing(self.store._connect()) as db:
            linked = self._linked_id(db, request_id)
            if linked is None:
                raise ProjectNotFound("La solicitud de Deska no está asociada en esta base.")
            return self.store._get(db, linked)

    def snapshot(self, request_id: UUID, *, public_snapshot: bool) -> DeskaSnapshot:
        state = self.get(request_id)
        settings = self.store.get_execution(state.id) or {}
        if settings.get("resource_ids"):
            raise ProjectConflict("El proyecto tiene recursos privados y no se puede exportar a Deska.")
        request = DeskaRequest(request_id=request_id, brief=state.brief, public=True)
        events = self.store.events(state.id, after=max(-1, state.revision - _EVENT_LIMIT), limit=_EVENT_LIMIT)
        return export_snapshot(request, state, events, public_snapshot=public_snapshot)


def read_request(path: Path) -> DeskaRequest:
    with path.open("rb") as stream:
        data = stream.read(_LIMIT + 1)
    if len(data) > _LIMIT:
        raise ValueError("El archivo de intercambio supera 256 KiB.")
    return DeskaRequest.model_validate_json(data)


def submit_request(path: Path, intake: DeskaIntake) -> ProjectState:
    """Validate a public request and send it to a local, idempotent intake."""
    return intake(read_request(path))


def _public_label(value: str, pattern: re.Pattern[str] = _PUBLIC_LABEL) -> bool:
    return bool(pattern.fullmatch(value) and not CREDENTIALS.search(value))


def export_snapshot(
    request: DeskaRequest, state: ProjectState, events: Sequence[ProjectEvent] = (),
    *, public_snapshot: bool = False, provider: str = "", model: str = "", usage: Usage = Usage(),
) -> DeskaSnapshot:
    if public_snapshot is not True:
        raise ValueError("La proyección de estado debe estar autorizada para el panel.")
    if state.stage == Stage.ANALYZING:
        raise ProjectConflict("El panel actual no admite la etapa analyzing. Exporta cuando el proyecto avance.")
    snapshots = sorted(
        (
            event for event in events
            if event.project_id == state.id and event.sequence <= state.revision
            and event.stage != Stage.ANALYZING and _public_label(event.kind)
        ),
        key=lambda event: event.sequence,
    )[-_EVENT_LIMIT:]
    outcome = state.results.get(AgentRole.VALIDATOR)
    checks = ()
    if outcome and outcome.validation:
        checks = ("Validación aprobada.",) if outcome.validation.passed else ("Validación rechazada.",)
    refs = (
        tuple(ref for ref in state.accepted_artifacts if _public_label(ref, _OPAQUE_REF))[:20]
        if state.stage == Stage.COMPLETED else ()
    )
    return DeskaSnapshot(
        request_id=request.request_id, project_id=state.id, revision=state.revision, stage=state.stage,
        events=tuple(PublicEvent(sequence=event.sequence, stage=event.stage, kind=event.kind) for event in snapshots),
        accepted_artifacts=refs, error_code=state.error.code.value if state.error else "", checks=checks,
        provider=provider if _public_label(provider) else "",
        model=model if _public_label(model) else "", prompt_tokens=usage.prompt_tokens,
        completion_tokens=usage.completion_tokens,
        cost_usd=str(usage.cost_usd) if usage.cost_usd is not None else None,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Intercambia solicitudes públicas y estados con el panel Deska.")
    parser.add_argument("--db", default=default_database_path(), help="Base SQLite compartida con Timba.")
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate-request", help="Valida el archivo de solicitud.")
    validate.add_argument("request", type=Path)
    intake_command = commands.add_parser("import-request", help="Vincula una solicitud pública sin iniciar la ejecución.")
    intake_command.add_argument("request", type=Path)
    intake_command.add_argument("--project-id", type=UUID, help="Vincula explícitamente a un proyecto del mismo contenido.")
    show = commands.add_parser("show-project", help="Consulta el vínculo, la etapa y la revisión.")
    show.add_argument("request_id", type=UUID)
    export = commands.add_parser("export-status", help="Exporta el estado persistido del proyecto vinculado.")
    export.add_argument("request_id", type=UUID)
    export.add_argument("--public-snapshot", action="store_true", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "validate-request":
            request = read_request(args.request)
            print(f"Solicitud pública válida {request.request_id}")
            return 0
        if args.command == "import-request":
            request = read_request(args.request)
            intake = SQLiteDeskaIntake(SQLiteStore(args.db))
            state = intake(request, project_id=args.project_id)
            request_id = request.request_id
        else:
            intake = SQLiteDeskaIntake(SQLiteStore(args.db))
            request_id = args.request_id
            if args.command == "export-status":
                snapshot = intake.snapshot(request_id, public_snapshot=args.public_snapshot)
                print(snapshot.model_dump_json(by_alias=True, indent=2))
                return 0
            state = intake.get(request_id)
        print(json.dumps({
            "request_id": str(request_id), "project_id": str(state.id),
            "stage": state.stage.value, "revision": state.revision,
        }))
    except ProjectConflict as error:
        print(str(error), file=sys.stderr)
        return 2
    except ProjectNotFound:
        print("No existe la solicitud asociada o el proyecto indicado en esta base.", file=sys.stderr)
        return 2
    except (OSError, ValueError, sqlite3.Error):
        print("No se pudo procesar el intercambio. Revisa el archivo, la base y la autorización.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
