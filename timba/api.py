"""HTTP entry point and public project representations."""

import re
from os import environ
from pathlib import Path
from typing import Annotated, Literal, TypeVar
from uuid import UUID

from fastapi import BackgroundTasks, FastAPI, HTTPException, Path as HTTPPath, Query, Request, Response, status
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import AwareDatetime, ConfigDict, Field, ValidationError

from .contracts import AgentRole, Contract, Failure, ProjectEvent, ProjectState, RepairCount, Stage, Text
from .orchestrator import Orchestrator, ProjectBusy
from .web_runtime import (
    ArtifactDownload, ExecutionDenied, ExecutionOptions, RuntimeAvailabilityError, RuntimeBindings, load_runtime,
)
from .specialized import AcceptanceCriterion, Analysis, Approach, Blueprint, EvidenceOrigin, ResearchReport, SoftwareFormat
from .storage import ProjectConflict, ProjectNotFound, SQLiteStore

WEB_ROOT = Path(__file__).with_name("web")
MAX_ARTIFACT_BYTES = 16 * 1024 * 1024
SAFE_FILENAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
CSP = (
    "default-src 'self'; object-src 'none'; base-uri 'none'; "
    "frame-ancestors 'none'; form-action 'self'"
)


class ProjectBrief(Contract):
    brief: Text


class ProjectCreate(ProjectBrief):
    defer_start: bool = False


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
    execution_requested: bool = False


class ProjectResult(Contract):
    project_id: UUID
    artifact_refs: list[Text]


class ResourceOption(Contract):
    id: Text


class RuntimeStatus(Contract):
    available: bool
    message: Text
    reason: str | None = None
    model_is_local: bool | None = None
    runners_are_local: bool | None = None
    resources: list[ResourceOption] = Field(default_factory=list)
    public_search_topics: list[Text] = Field(default_factory=list)
    downloads: bool = False


class DeliveryArtifact(Contract):
    ref: Text
    download_url: str | None = None


class Delivery(Contract):
    project_id: UUID
    criteria: list[AcceptanceCriterion] = Field(default_factory=list)
    checks: list[Text] = Field(default_factory=list)
    artifacts: list[DeliveryArtifact]
    opening_available: bool = False


class ResearchSource(Contract):
    title: Text
    url: Text
    verification: EvidenceOrigin


class ResearchFindings(Contract):
    status: Literal["results", "no_results", "not_available"]
    sources: list[ResearchSource]


class DesignFindings(Contract):
    format: SoftwareFormat
    approach: Approach
    summary: Text
    deliverables: list[Text]


class ProjectFindings(Contract):
    missing_information: list[Text]
    research: ResearchFindings | None
    design: DesignFindings | None
    validation_checks: list[Text]


class EventPage(Contract):
    after: Annotated[int, Field(ge=-1, le=2**63 - 1)] = -1
    limit: Annotated[int, Field(ge=1, le=1000)] = 100


def get_project_result(project: ProjectState) -> ProjectResult:
    if project.stage is not Stage.COMPLETED:
        raise ProjectConflict(f"Resultado no disponible en el estado {project.stage}.")
    return ProjectResult(project_id=project.id, artifact_refs=project.accepted_artifacts)


Output = TypeVar("Output", bound=Contract)


def _recorded_output(project: ProjectState, role: AgentRole, model: type[Output]) -> Output | None:
    result = project.results.get(role)
    if not result or not result.ok:
        return None
    try:
        return model.model_validate(result.outputs)
    except ValidationError:
        return None  # Legacy compositions may have stored a different output shape.


def default_database_path() -> str:
    return environ.get("TIMBA_DB", "timba.sqlite3")


def _run_in_background(orchestrator: Orchestrator, project_id: UUID) -> None:
    try:
        orchestrator.run(project_id)
    except ProjectBusy:
        # An existing worker owns this project.
        pass


def create_app(
    store: SQLiteStore, *, orchestrator: Orchestrator | None = None,
    runtime: RuntimeBindings | None = None, runtime_error: RuntimeAvailabilityError | None = None,
) -> FastAPI:
    if orchestrator is not None and runtime is not None:
        raise ValueError("Configura una sola composición del runtime.")
    app = FastAPI(title="Timba")
    app.mount("/assets", StaticFiles(directory=WEB_ROOT, check_dir=False), name="assets")
    unavailable = runtime_error or RuntimeAvailabilityError("runtime_unconfigured")

    def status_view(project: ProjectState) -> ProjectStatus:
        return ProjectStatus.model_validate(project).model_copy(
            update={"execution_requested": store.get_execution(project.id) is not None},
        )

    def approved_resolver(project_id: UUID):
        settings = store.get_execution(project_id)
        if runtime is None or settings is None or settings.get("runtime_id") != runtime.runtime_id:
            return None
        return runtime.artifact_resolver

    @app.get("/", include_in_schema=False)
    def workspace() -> FileResponse:
        return FileResponse(
            WEB_ROOT / "index.html",
            headers={"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff"},
        )

    @app.get("/runtime")
    def inspect_runtime(project_id: UUID | None = None) -> RuntimeStatus:
        if project_id is not None:
            store.get(project_id)
        if runtime is None:
            return RuntimeStatus(
                available=False,
                message=unavailable.public_message,
                reason=unavailable.code,
            )
        return RuntimeStatus(
            available=True,
            message=(
                f"Runtime configurado ({runtime.runtime_id})."
                if runtime.public_search_topics else "Falta configurar temas públicos de investigación."
            ),
            model_is_local=runtime.model_is_local,
            runners_are_local=runtime.runners_are_local,
            resources=[ResourceOption(id=item.id) for item in runtime.allowed_resources(project_id)],
            public_search_topics=list(runtime.public_search_topics),
            downloads=runtime.artifact_resolver is not None,
        )

    @app.exception_handler(ProjectNotFound)
    async def project_not_found(_request: Request, exc: ProjectNotFound) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(exc)})

    @app.exception_handler(ProjectConflict)
    async def project_conflict(_request: Request, exc: ProjectConflict) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(exc)})

    @app.exception_handler(ExecutionDenied)
    async def execution_denied(_request: Request, exc: ExecutionDenied) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.get("/projects")
    def list_projects(limit: Annotated[int, Query(ge=1, le=100)] = 100) -> list[ProjectStatus]:
        return [status_view(project) for project in store.list_projects(limit=limit)]

    @app.post("/projects", status_code=status.HTTP_201_CREATED)
    def create_project(request: ProjectCreate, background_tasks: BackgroundTasks) -> ProjectStatus:
        project = store.create(request.brief)
        if orchestrator is not None and not request.defer_start:
            background_tasks.add_task(_run_in_background, orchestrator, project.id)
        return ProjectStatus.model_validate(project)

    @app.get("/projects/{project_id}")
    def read_project(project_id: UUID) -> ProjectStatus:
        return status_view(store.get(project_id))

    @app.get("/projects/{project_id}/execution")
    def read_execution(project_id: UUID) -> ExecutionOptions | None:
        saved = store.get_execution(project_id)
        if saved is None:
            return None
        return ExecutionOptions.model_validate({key: value for key, value in saved.items() if key != "runtime_id"})

    @app.post("/projects/{project_id}/start", status_code=status.HTTP_202_ACCEPTED)
    def start_project(
        project_id: UUID, options: ExecutionOptions, background_tasks: BackgroundTasks,
    ) -> ProjectStatus:
        project = store.get(project_id)
        if runtime is None:
            raise HTTPException(status_code=503, detail=f"{unavailable.public_message} La solicitud sigue guardada.")
        agents = runtime.agents_for(project, options)
        reserved = store.reserve_execution(project_id, {**options.canonical(), "runtime_id": runtime.runtime_id})
        background_tasks.add_task(
            _run_in_background, Orchestrator(store, agents, runtime_id=runtime.runtime_id), project_id,
        )
        return status_view(reserved)

    @app.get("/projects/{project_id}/events")
    def read_events(project_id: UUID, page: Annotated[EventPage, Query()]) -> list[ProjectEvent]:
        return store.events(project_id, after=page.after, limit=page.limit)

    @app.get("/projects/{project_id}/findings")
    def read_findings(project_id: UUID) -> ProjectFindings:
        project = store.get(project_id)
        analysis = _recorded_output(project, AgentRole.ANALYST, Analysis)
        report = _recorded_output(project, AgentRole.RESEARCHER, ResearchReport)
        design = _recorded_output(project, AgentRole.ARCHITECT, Blueprint)
        verifier = project.results.get(AgentRole.VALIDATOR)
        return ProjectFindings(
            missing_information=analysis.missing_indispensable if analysis else [],
            research=ResearchFindings(
                status=report.status,
                sources=[
                    ResearchSource(title=source.title, url=source.url, verification=source.verification)
                    for source in report.sources
                ],
            ) if report else None,
            design=DesignFindings(
                format=design.format, approach=design.approach,
                summary=design.summary, deliverables=design.deliverables,
            ) if design else None,
            validation_checks=(
                verifier.validation.checks
                if project.stage is Stage.FAILED and verifier and verifier.validation else []
            ),
        )

    @app.get("/projects/{project_id}/result")
    def read_result(project_id: UUID) -> ProjectResult:
        return get_project_result(store.get(project_id))

    @app.get("/projects/{project_id}/delivery")
    def read_delivery(project_id: UUID) -> Delivery:
        project = store.get(project_id)
        approved = get_project_result(project)
        design = _recorded_output(project, AgentRole.ARCHITECT, Blueprint)
        verifier = project.results.get(AgentRole.VALIDATOR)
        downloads = approved_resolver(project.id) is not None
        return Delivery(
            project_id=project.id,
            criteria=design.acceptance_criteria if design else [],
            checks=verifier.validation.checks if verifier and verifier.validation else [],
            artifacts=[
                DeliveryArtifact(
                    ref=ref, download_url=f"/projects/{project.id}/artifacts/{index}" if downloads else None,
                )
                for index, ref in enumerate(approved.artifact_refs)
            ],
        )

    @app.get("/projects/{project_id}/artifacts/{index}", response_class=Response)
    def download_artifact(project_id: UUID, index: Annotated[int, HTTPPath(ge=0)]) -> Response:
        approved = get_project_result(store.get(project_id))
        if index >= len(approved.artifact_refs):
            raise HTTPException(status_code=404, detail="Artefacto aprobado no encontrado.")
        resolve = approved_resolver(project_id)
        if resolve is None:
            raise HTTPException(status_code=503, detail="El runtime autorizado no proporciona esta descarga.")
        try:
            artifact = resolve(project_id, approved.artifact_refs[index])
        except (OSError, ValueError):
            raise HTTPException(status_code=502, detail="El runtime no pudo resolver el artefacto.") from None
        if artifact is None:
            raise HTTPException(status_code=404, detail="El runtime no proporcionó ese artefacto.")
        if (
            not isinstance(artifact, ArtifactDownload) or not isinstance(artifact.filename, str)
            or not SAFE_FILENAME.fullmatch(artifact.filename)
            or not isinstance(artifact.content, bytes) or len(artifact.content) > MAX_ARTIFACT_BYTES
        ):
            raise HTTPException(status_code=502, detail="El runtime devolvió un artefacto que no puede descargarse.")
        return Response(
            artifact.content, media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="{artifact.filename}"',
                "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox; default-src 'none'",
                "Cache-Control": "no-store",
            },
        )

    @app.post("/projects/{project_id}/cancel")
    def cancel_project(project_id: UUID) -> ProjectStatus:
        return status_view(store.cancel(project_id))

    return app


def create_default_app() -> FastAPI:
    store = SQLiteStore(default_database_path())
    reference = environ.get("TIMBA_RUNTIME_FACTORY")
    runtime = None
    runtime_error = None
    if reference:
        try:
            runtime = load_runtime(reference)
        except RuntimeAvailabilityError as error:
            runtime_error = error
        except Exception:
            runtime_error = RuntimeAvailabilityError("runtime_load_failed")
    app = create_app(store, runtime=runtime, runtime_error=runtime_error)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
    return app
