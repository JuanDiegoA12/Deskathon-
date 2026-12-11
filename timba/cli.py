"""Local project commands over the same SQLite store as the API."""

import argparse
import sys
from collections.abc import Sequence
from importlib import import_module
from sqlite3 import Error as SQLiteError
from uuid import UUID

from pydantic import TypeAdapter

from .agents import AgentSet
from .api import EventPage, ProjectBrief, ProjectResult, ProjectStatus, default_database_path, get_project_result
from .contracts import ProjectEvent, Stage
from .orchestrator import Orchestrator
from .storage import ProjectConflict, ProjectNotFound, SQLiteStore


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m timba", description="Gestiona proyectos de Timba.")
    parser.add_argument("--db", default=default_database_path(), help="Ruta de la base de datos SQLite.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create", help="Crea una solicitud en cola.").add_argument("brief")

    for name, description in (
        ("show", "Consulta el estado del proyecto."),
        ("result", "Consulta los artefactos validados."),
        ("cancel", "Cancela un proyecto activo."),
    ):
        commands.add_parser(name, help=description).add_argument("project_id", type=UUID)

    events = commands.add_parser("events", help="Consulta los eventos en orden de secuencia.")
    events.add_argument("project_id", type=UUID)
    page = EventPage()
    events.add_argument("--after", type=int, default=page.after, help="Secuencia después de la cual consultar.")
    events.add_argument("--limit", type=int, default=page.limit, help="Cantidad de eventos, de 1 a 1000.")

    run = commands.add_parser("run", help="Ejecuta un proyecto con una composición explícita.")
    run.add_argument("project_id", type=UUID)
    run.add_argument("--agents", required=True, metavar="MODULO:FACTORY", help="Fábrica local de agentes de confianza.")
    return parser


def _load_agents(reference: str) -> AgentSet:
    module, separator, name = reference.partition(":")
    if not (module and separator and name):
        raise ValueError("Usa --agents MODULO:FACTORY.")

    try:
        factory = getattr(import_module(module), name)
        agents = factory()
    except Exception as exc:
        raise ValueError(f"No se pudo cargar la fábrica de agentes {reference} ({type(exc).__name__}).") from exc
    if not isinstance(agents, AgentSet):
        raise ValueError("La fábrica indicada debe devolver un AgentSet.")
    return agents


def _execute(store: SQLiteStore, args: argparse.Namespace) -> ProjectStatus | ProjectResult | list[ProjectEvent]:
    match args.command:
        case "create":
            project = store.create(ProjectBrief(brief=args.brief).brief)
        case "show":
            project = store.get(args.project_id)
        case "events":
            page = EventPage(after=args.after, limit=args.limit)
            return store.events(args.project_id, after=page.after, limit=page.limit)
        case "result":
            return get_project_result(store.get(args.project_id))
        case "cancel":
            project = store.cancel(args.project_id)
        case "run":
            project = Orchestrator(store, _load_agents(args.agents)).run(args.project_id)
    return ProjectStatus.model_validate(project)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        payload = _execute(SQLiteStore(args.db), args)
    except (ProjectNotFound, ProjectConflict, ValueError, OSError, SQLiteError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if isinstance(payload, list):
        print(TypeAdapter(list[ProjectEvent]).dump_json(payload).decode())
    else:
        print(payload.model_dump_json())
    if args.command == "run" and isinstance(payload, ProjectStatus) and payload.stage is not Stage.COMPLETED:
        return 1
    return 0
