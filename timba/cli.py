"""Local project commands over the same SQLite store as the API."""

import argparse
import json
import sys
from collections.abc import Sequence
from importlib import import_module
from os import environ
from sqlite3 import Error as SQLiteError
from uuid import UUID

from pydantic import TypeAdapter

from .agents import AgentSet
from .api import EventPage, ProjectBrief, ProjectResult, ProjectStatus, default_access_profile, default_database_path, get_project_result
from .contracts import ProjectEvent, Stage
from .identity import AccessProfile, Actor, IssuedCredential, Role
from .orchestrator import Orchestrator
from .storage import ProjectConflict, ProjectNotFound, SQLiteStore


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m timba", description="Gestiona proyectos de Timba.")
    parser.add_argument("--db", default=default_database_path(), help="Ruta de la base de datos SQLite.")
    parser.add_argument("--profile", choices=list(AccessProfile), help="Perfil local o multiuser. Variable TIMBA_PROFILE.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create", help="Crea una solicitud en cola.").add_argument("brief")
    commands.add_parser("list", help="Lista los proyectos accesibles.")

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

    bootstrap = commands.add_parser("bootstrap-admin", help="Crea el primer administrador y activa multiuser.")
    bootstrap.add_argument("name")
    create = commands.add_parser("identity-create", help="Emite una credencial para una identidad nueva.")
    create.add_argument("name")
    create.add_argument("--role", choices=list(Role), default=Role.OPERATOR)
    for name, help_text in (
        ("identity-rotate", "Reemplaza la credencial de una identidad."),
        ("identity-revoke", "Inhabilita la credencial de una identidad."),
    ):
        commands.add_parser(name, help=help_text).add_argument("user_id", type=UUID)
    commands.add_parser("legacy-list", help="Lista los UUID de proyectos históricos sin asignar.")
    assignment = commands.add_parser("assign-legacy", help="Asigna un propietario explícito a un proyecto histórico.")
    assignment.add_argument("project_id", type=UUID)
    assignment.add_argument("owner_id", type=UUID)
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


def _execute(
    store: SQLiteStore, args: argparse.Namespace,
) -> ProjectStatus | ProjectResult | list[ProjectEvent] | list[ProjectStatus]:
    match args.command:
        case "create":
            project = store.create(ProjectBrief(brief=args.brief).brief)
        case "list":
            return [ProjectStatus.model_validate(project) for project in store.list_projects()]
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


def _credential_json(credential: IssuedCredential) -> str:
    return json.dumps({
        "user_id": str(credential.actor.user_id),
        "name": credential.actor.name,
        "role": credential.actor.role,
        "token": credential.token,
    })


def _manage_identity(store: SQLiteStore, args: argparse.Namespace, actor: Actor) -> str:
    match args.command:
        case "identity-create":
            return _credential_json(store.create_identity(actor, args.name, args.role))
        case "identity-rotate":
            return _credential_json(store.rotate_identity(actor, args.user_id))
        case "identity-revoke":
            store.revoke_identity(actor, args.user_id)
            return json.dumps({"user_id": str(args.user_id)})
        case "legacy-list":
            return json.dumps([str(project_id) for project_id in store.legacy_projects(actor)])
        case "assign-legacy":
            store.assign_legacy(actor, args.project_id, args.owner_id)
            return json.dumps({"project_id": str(args.project_id), "owner_id": str(args.owner_id)})
    raise ValueError("Comando de identidad desconocido.")


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        profile = AccessProfile(args.profile) if args.profile else default_access_profile()
        store = SQLiteStore(args.db)
        identity_commands = {"bootstrap-admin", "identity-create", "identity-rotate", "identity-revoke", "legacy-list", "assign-legacy"}
        if profile is AccessProfile.LOCAL:
            store.require_local()
            if args.command in identity_commands:
                raise ValueError("Usa --profile multiuser para gestionar las identidades.")
        else:
            if args.command == "bootstrap-admin":
                print(_credential_json(store.bootstrap_admin(args.name)))
                return 0
            actor = store.authenticate(environ.get("TIMBA_USER_TOKEN", ""))
            if args.command in identity_commands:
                print(_manage_identity(store, args, actor))
                return 0
            if args.command == "run":
                raise ValueError("Inicia la ejecución desde la API con el runtime autorizado para el proyecto.")
            store = store.for_actor(actor)
        payload = _execute(store, args)
    except (ProjectNotFound, ProjectConflict, ValueError, OSError, SQLiteError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if isinstance(payload, list):
        adapter = TypeAdapter(list[ProjectStatus]) if args.command == "list" else TypeAdapter(list[ProjectEvent])
        print(adapter.dump_json(payload).decode())
    else:
        print(payload.model_dump_json())
    if args.command == "run" and isinstance(payload, ProjectStatus) and payload.stage is not Stage.COMPLETED:
        return 1
    return 0
