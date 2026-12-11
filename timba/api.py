"""HTTP entry point and public project representations."""

from os import environ
from typing import Annotated
from uuid import UUID

from fastapi import BackgroundTasks, FastAPI, Query, Request, status
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, ConfigDict, Field

from .contracts import Contract, Failure, ProjectEvent, ProjectState, RepairCount, Stage, Text
from .orchestrator import Orchestrator, ProjectBusy
from .storage import ProjectConflict, ProjectNotFound, SQLiteStore


class ProjectBrief(Contract):
    brief: Text


class ProjectStatus(Contract):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    brief: Text
    stage: Stage
    repairs: RepairCount
    revision: Annotated[int, Field(ge=0)]
    created_at: AwareDatetime
    updated_at: AwareDatetime
    error: Failure | None


class ProjectResult(Contract):
    project_id: UUID
    artifact_refs: list[Text]


class EventPage(Contract):
    after: Annotated[int, Field(ge=-1, le=2**63 - 1)] = -1
    limit: Annotated[int, Field(ge=1, le=1000)] = 100


def get_project_result(project: ProjectState) -> ProjectResult:
    if project.stage is not Stage.COMPLETED:
        raise ProjectConflict(f"Resultado no disponible en el estado {project.stage}.")
    return ProjectResult(project_id=project.id, artifact_refs=project.accepted_artifacts)


def default_database_path() -> str:
    return environ.get("TIMBA_DB", "timba.sqlite3")


def _run_in_background(orchestrator: Orchestrator, project_id: UUID) -> None:
    try:
        orchestrator.run(project_id)
    except ProjectBusy:
        # An existing worker owns this project.
        pass


def create_app(store: SQLiteStore, *, orchestrator: Orchestrator | None = None) -> FastAPI:
    app = FastAPI(title="Timba")

    @app.exception_handler(ProjectNotFound)
    async def project_not_found(_request: Request, exc: ProjectNotFound) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(exc)})

    @app.exception_handler(ProjectConflict)
    async def project_conflict(_request: Request, exc: ProjectConflict) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(exc)})

    @app.post("/projects", status_code=status.HTTP_201_CREATED)
    def create_project(request: ProjectBrief, background_tasks: BackgroundTasks) -> ProjectStatus:
        project = store.create(request.brief)
        if orchestrator is not None:
            background_tasks.add_task(_run_in_background, orchestrator, project.id)
        return ProjectStatus.model_validate(project)

    @app.get("/projects/{project_id}")
    def read_project(project_id: UUID) -> ProjectStatus:
        return ProjectStatus.model_validate(store.get(project_id))

    @app.get("/projects/{project_id}/events")
    def read_events(project_id: UUID, page: Annotated[EventPage, Query()]) -> list[ProjectEvent]:
        return store.events(project_id, after=page.after, limit=page.limit)

    @app.get("/projects/{project_id}/result")
    def read_result(project_id: UUID) -> ProjectResult:
        return get_project_result(store.get(project_id))

    @app.post("/projects/{project_id}/cancel")
    def cancel_project(project_id: UUID) -> ProjectStatus:
        return ProjectStatus.model_validate(store.cancel(project_id))

    return app


def create_default_app() -> FastAPI:
    return create_app(SQLiteStore(default_database_path()))
