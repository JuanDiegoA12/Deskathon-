"""File exchange between the Deska panel and the independently composed core."""

import argparse
import json
import re
from pathlib import Path
from typing import Annotated, Literal, Protocol
from uuid import UUID

from pydantic import Field, ValidationError

from timba.contracts import AgentRole, Contract, ProjectEvent, ProjectState, Stage, Text
from timba.runtime.core import has_known_secret
from timba.runtime.models import Usage

_PUBLIC_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9. :_/-]{0,119}")
_OPAQUE_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,159}")
_LIMIT = 256 * 1024


class DeskaRequest(Contract):
    request_id: UUID
    brief: Annotated[Text, Field(max_length=1200)]
    public: Literal[True]


class DeskaIntake(Protocol):
    def __call__(self, request: DeskaRequest, /) -> ProjectState: ...


class PublicEvent(Contract):
    sequence: Annotated[int, Field(ge=0)]
    stage: Stage
    kind: str


class DeskaSnapshot(Contract):
    schema_version: Literal[1] = Field(1, serialization_alias="schema")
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


def _read(path: Path) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(_LIMIT + 1)
    if len(data) > _LIMIT:
        raise ValueError("El archivo de intercambio supera 256 KiB.")
    return data


def read_request(path: Path) -> DeskaRequest:
    request = DeskaRequest.model_validate_json(_read(path))
    if has_known_secret(request.brief):
        raise ValueError("La solicitud contiene una posible credencial.")
    return request


def submit_request(path: Path, intake: DeskaIntake) -> ProjectState:
    """Call Matu's intake when composed. The intake owns deduplication by request_id."""
    return intake(read_request(path))


def export_snapshot(
    request: DeskaRequest, state: ProjectState, events: tuple[ProjectEvent, ...] = (),
    *, public_snapshot: bool = False, provider: str = "", model: str = "", usage: Usage = Usage(),
) -> DeskaSnapshot:
    if public_snapshot is not True:
        raise ValueError("La proyección de estado debe estar autorizada para el panel.")
    snapshots = sorted(
        (event for event in events if event.project_id == state.id and _PUBLIC_LABEL.fullmatch(event.kind)),
        key=lambda event: event.sequence,
    )[-25:]
    outcome = state.results.get(AgentRole.VALIDATOR)
    checks = ()
    if outcome and outcome.validation:
        checks = ("Validación aprobada.",) if outcome.validation.passed else ("Validación rechazada.",)
    refs = (
        tuple(ref for ref in state.accepted_artifacts if _OPAQUE_REF.fullmatch(ref))[:20]
        if state.stage == Stage.COMPLETED else ()
    )
    return DeskaSnapshot(
        request_id=request.request_id, project_id=state.id, revision=state.revision, stage=state.stage,
        events=tuple(PublicEvent(sequence=event.sequence, stage=event.stage, kind=event.kind) for event in snapshots),
        accepted_artifacts=refs, error_code=state.error.code.value if state.error else "", checks=checks,
        provider=provider if _PUBLIC_LABEL.fullmatch(provider) else "",
        model=model if _PUBLIC_LABEL.fullmatch(model) else "", prompt_tokens=usage.prompt_tokens,
        completion_tokens=usage.completion_tokens,
        cost_usd=str(usage.cost_usd) if usage.cost_usd is not None else None,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Intercambia solicitudes públicas y estados con el panel Deska.")
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate-request")
    validate.add_argument("request", type=Path)
    export = commands.add_parser("export-status")
    export.add_argument("request", type=Path)
    export.add_argument("state", type=Path)
    export.add_argument("--events", type=Path)
    export.add_argument("--provider", default="")
    export.add_argument("--model", default="")
    export.add_argument("--usage", type=Path)
    export.add_argument("--public-snapshot", action="store_true", required=True)
    args = parser.parse_args()
    try:
        request = read_request(args.request)
        if args.command == "validate-request":
            print(f"Solicitud pública válida {request.request_id}")
            return 0
        state = ProjectState.model_validate_json(_read(args.state))
        events = tuple(ProjectEvent.model_validate(event) for event in json.loads(_read(args.events))) if args.events else ()
        usage = Usage.model_validate_json(_read(args.usage)) if args.usage else Usage()
        snapshot = export_snapshot(
            request, state, events, public_snapshot=args.public_snapshot,
            provider=args.provider, model=args.model, usage=usage,
        )
        print(snapshot.model_dump_json(by_alias=True, indent=2))
    except (OSError, ValueError, TypeError, ValidationError):
        parser.exit(2, "No se pudo procesar el intercambio. Revisa los archivos y la autorización.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
