"""HTTP entry point and public project representations."""

import re
from dataclasses import replace
from hashlib import sha256
from ipaddress import ip_address
from os import environ
from pathlib import Path
from secrets import compare_digest
from typing import Annotated, Literal, TypeVar
from uuid import UUID

from anyio import fail_after
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Path as HTTPPath, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AwareDatetime, ConfigDict, Field, ValidationError, model_serializer
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .contracts import (
    AgentRole, Contract, Failure, ProjectEvent, ProjectState, RepairCount, ScanFinding, ScanStatus, ScanTool,
    SecurityReport, Stage, Text,
)
from .identity import AccessProfile, IdentityDenied, Role
from .orchestrator import Orchestrator, ProjectBusy
from .security import SecurityProfile
from .web_runtime import (
    ArtifactDownload, ExecutionDenied, ExecutionOptions, RuntimeAvailabilityError, RuntimeBindings, load_runtime,
)
from .specialized import AcceptanceCriterion, Analysis, Approach, Blueprint, EvidenceOrigin, ResearchReport, SoftwareFormat
from .storage import ProjectConflict, ProjectNotFound, SQLiteStore

WEB_ROOT = Path(__file__).with_name("web")
MAX_REQUEST_BYTES = 64 * 1024
REQUEST_BODY_TIMEOUT = 10
MAX_ARTIFACT_BYTES = 16 * 1024 * 1024
SAFE_FILENAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
API_TOKEN = re.compile(r"[A-Za-z0-9_-]{32,128}")
LOCAL_HOST = re.compile(r"(127\.0\.0\.1|localhost|\[::1\]|testserver)(?::([0-9]{1,5}))?", re.ASCII)
JSON_MEDIA_TYPE = re.compile(r"application/(?:json|[a-z0-9!#$&^_.+-]+\+json)", re.ASCII)
PUBLIC_WEB_PATHS = frozenset(("/", "/assets/app.css", "/assets/app.js"))
CSP = (
    "default-src 'self'; object-src 'none'; base-uri 'none'; "
    "frame-ancestors 'none'; form-action 'self'"
)
SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": CSP,
    "Cross-Origin-Resource-Policy": "same-origin",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
}


def _is_loopback_peer(scope: Scope) -> bool:
    client = scope.get("client")
    if not client:
        return False
    try:
        return ip_address(client[0]).is_loopback
    except ValueError:
        return False


class LocalHTTPBoundary:
    def __init__(self, app: ASGIApp, *, api_token: str | None, store: SQLiteStore, profile: AccessProfile):
        self.app = app
        self.token = api_token.encode("ascii") if api_token is not None else None
        self.store = store
        self.profile = profile

    def _check_context(self, scope: Scope, headers: Headers) -> None:
        hosts = headers.getlist("host")
        host = hosts[0].lower() if len(hosts) == 1 else ""
        match = LOCAL_HOST.fullmatch(host)
        if not match or (match[2] and not 1 <= int(match[2]) <= 65535):
            raise HTTPException(400, "Host inválido para el servicio local.")
        protected = self.token is not None or self.profile is AccessProfile.MULTIUSER
        if protected and (match[1] == "testserver" or not _is_loopback_peer(scope)):
            raise HTTPException(403, "Acceso limitado al equipo local.")
        origins = headers.getlist("origin")
        sites = headers.getlist("sec-fetch-site")
        if (origins and origins != [f"{scope['scheme']}://{host}"]) or (
            sites and sites not in (["same-origin"], ["none"])
        ):
            raise HTTPException(403, "Origen no autorizado.")

    def _authorize(self, scope: Scope, headers: Headers) -> None:
        if scope["method"] in {"GET", "HEAD"} and scope["path"] in PUBLIC_WEB_PATHS:
            return
        if self.profile is AccessProfile.LOCAL:
            try:
                self.store.require_local()
            except IdentityDenied as exc:
                raise HTTPException(403, str(exc)) from None
            if self.token is None:
                return
        credentials = headers.getlist("authorization")
        value = ""
        if len(credentials) == 1:
            scheme, _, token = credentials[0].partition(" ")
            if scheme.lower() == "bearer":
                value = token
        if self.profile is AccessProfile.MULTIUSER:
            try:
                scope.setdefault("state", {})["timba_store"] = self.store.for_actor(self.store.authenticate(value))
                return
            except IdentityDenied as exc:
                raise HTTPException(401, str(exc), headers={"WWW-Authenticate": "Bearer"}) from None
        if self.token is None or not compare_digest(value.encode("latin-1"), self.token):
            raise HTTPException(401, "Introduce un token local válido.", headers={"WWW-Authenticate": "Bearer"})

    @staticmethod
    async def _read_body(headers: Headers, receive: Receive) -> bytes | None:
        lengths = headers.getlist("content-length")
        if lengths:
            if len(lengths) != 1 or not re.fullmatch(r"[0-9]+", lengths[0]):
                raise HTTPException(400, "Longitud de solicitud inválida.")
            declared_length = lengths[0].lstrip("0") or "0"
            if len(declared_length) > len(str(MAX_REQUEST_BYTES)) or int(declared_length) > MAX_REQUEST_BYTES:
                raise HTTPException(413, "La solicitud supera el límite de 64 KiB.")

        content_types = headers.getlist("content-type")
        json_media_type = len(content_types) == 1 and JSON_MEDIA_TYPE.fullmatch(
            content_types[0].partition(";")[0].strip().lower(),
        )
        body = bytearray()
        try:
            with fail_after(REQUEST_BODY_TIMEOUT):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return None
                    chunk = message.get("body", b"")
                    if len(body) + len(chunk) > MAX_REQUEST_BYTES:
                        raise HTTPException(413, "La solicitud supera el límite de 64 KiB.")
                    if chunk and not json_media_type:
                        raise HTTPException(415, "El cuerpo de la solicitud debe ser JSON.")
                    body.extend(chunk)
                    if not message.get("more_body", False):
                        return bytes(body)
        except TimeoutError:
            raise HTTPException(408, "No se recibió a tiempo la solicitud completa.") from None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_security_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                response_headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    response_headers.setdefault(name, value)
            await send(message)

        headers = Headers(scope=scope)
        try:
            self._check_context(scope, headers)
            await run_in_threadpool(self._authorize, scope, headers)
            body = await self._read_body(headers, receive)
        except HTTPException as exc:
            response = JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=exc.headers)
            await response(scope, receive, send_with_security_headers)
            return
        if body is None:
            return

        async def replay_body() -> Message:
            nonlocal body
            if body is None:
                return await receive()
            message = {"type": "http.request", "body": body}
            body = None
            return message

        await self.app(scope, replay_body, send_with_security_headers)


class ProjectBrief(Contract):
    brief: Text


class ProjectCreate(ProjectBrief):
    defer_start: bool = False


class IdentityStatus(Contract):
    profile: AccessProfile
    user_id: UUID | None = None
    name: str | None = None
    role: Role | None = None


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


class SecurityProjection(Contract):
    security: SecurityReport | None = None

    @model_serializer(mode="wrap")
    def omit_absent_security(self, serialize):
        data = serialize(self)
        if self.security is None:
            data.pop("security", None)
        return data


class Delivery(SecurityProjection):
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
    acceptance_criteria: list[AcceptanceCriterion]
    security_profile: SecurityProfile | None


class ScanSummary(Contract):
    tool: ScanTool
    status: ScanStatus
    required: bool
    version: str | None
    evidence: Text
    findings: tuple[ScanFinding, ...]


class ProjectFindings(SecurityProjection):
    missing_information: list[Text]
    research: ResearchFindings | None
    design: DesignFindings | None
    validation_checks: list[Text]
    scans: tuple[ScanSummary, ...] = ()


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


def default_access_profile() -> AccessProfile:
    return AccessProfile(environ.get("TIMBA_PROFILE", AccessProfile.LOCAL))


def _run_in_background(orchestrator: Orchestrator, project_id: UUID) -> None:
    try:
        with orchestrator.store._worker_scope(project_id):
            orchestrator.run(project_id)
    except (IdentityDenied, ProjectBusy, ProjectNotFound):
        # The authorization can disappear before the worker starts.
        pass


def create_app(
    store: SQLiteStore, *, orchestrator: Orchestrator | None = None,
    runtime: RuntimeBindings | None = None, runtime_error: RuntimeAvailabilityError | None = None,
    api_token: str | None = None, profile: AccessProfile | str = AccessProfile.LOCAL,
) -> FastAPI:
    profile = AccessProfile(profile)
    if orchestrator is not None and runtime is not None:
        raise ValueError("Configura una sola composición del runtime.")
    if profile is AccessProfile.MULTIUSER and (orchestrator is not None or api_token is not None):
        raise ValueError("El perfil multiuser requiere identidades individuales y una composición por proyecto.")
    if api_token is not None and not API_TOKEN.fullmatch(api_token):
        raise ValueError("TIMBA_API_TOKEN debe contener entre 32 y 128 caracteres en formato base64url.")
    if profile is AccessProfile.LOCAL:
        try:
            store.require_local()
        except IdentityDenied as exc:
            raise ValueError(str(exc)) from None
    app = FastAPI(title="Timba")
    app.add_middleware(LocalHTTPBoundary, api_token=api_token, store=store, profile=profile)
    app.mount("/assets", StaticFiles(directory=WEB_ROOT, check_dir=False), name="assets")
    unavailable = runtime_error or RuntimeAvailabilityError("runtime_unconfigured")

    def authorized_store(request: Request) -> SQLiteStore:
        if profile is AccessProfile.MULTIUSER:
            return request.state.timba_store
        return store

    def status_view(project: ProjectState, scope: SQLiteStore) -> ProjectStatus:
        return ProjectStatus.model_validate(project).model_copy(
            update={"execution_requested": scope.get_execution(project.id) is not None},
        )

    def approved_resolver(project_id: UUID, scope: SQLiteStore):
        settings = scope.get_execution(project_id)
        if runtime is None or settings is None or settings.get("runtime_id") != runtime.runtime_id:
            return None
        return runtime.artifact_resolver

    @app.get("/", include_in_schema=False)
    def workspace() -> FileResponse:
        return FileResponse(WEB_ROOT / "index.html")

    @app.get("/identity")
    def identity(scope: SQLiteStore = Depends(authorized_store)) -> IdentityStatus:
        actor = scope.actor
        if actor is None:
            return IdentityStatus(profile=profile)
        return IdentityStatus(profile=profile, user_id=actor.user_id, name=actor.name, role=actor.role)

    @app.get("/runtime")
    def inspect_runtime(project_id: UUID | None = None, scope: SQLiteStore = Depends(authorized_store)) -> RuntimeStatus:
        if project_id is not None:
            scope.get(project_id)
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
            resources=[
                ResourceOption(id=item.id) for item in runtime.allowed_resources(project_id)
                if profile is AccessProfile.LOCAL or item.project_id is not None
            ],
            public_search_topics=list(runtime.public_search_topics),
            downloads=runtime.artifact_resolver is not None,
        )

    @app.exception_handler(ProjectNotFound)
    async def project_not_found(_request: Request, exc: ProjectNotFound) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(exc)})

    @app.exception_handler(IdentityDenied)
    async def identity_denied(_request: Request, exc: IdentityDenied) -> JSONResponse:
        return JSONResponse(status_code=403, content={"detail": str(exc)})

    @app.exception_handler(ProjectConflict)
    async def project_conflict(_request: Request, exc: ProjectConflict) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(exc)})

    @app.exception_handler(ExecutionDenied)
    async def execution_denied(_request: Request, exc: ExecutionDenied) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": "Revisa los datos de la solicitud."})

    @app.exception_handler(Exception)
    async def unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500, content={"detail": "Timba no pudo completar la solicitud."}, headers=SECURITY_HEADERS,
        )

    @app.get("/projects")
    def list_projects(
        limit: Annotated[int, Query(ge=1, le=100)] = 100, scope: SQLiteStore = Depends(authorized_store),
    ) -> list[ProjectStatus]:
        return [status_view(project, scope) for project in scope.list_projects(limit=limit)]

    @app.post("/projects", status_code=status.HTTP_201_CREATED)
    def create_project(
        request: ProjectCreate, background_tasks: BackgroundTasks, scope: SQLiteStore = Depends(authorized_store),
    ) -> ProjectStatus:
        project = scope.create(request.brief)
        if orchestrator is not None and not request.defer_start:
            background_tasks.add_task(_run_in_background, orchestrator, project.id)
        return ProjectStatus.model_validate(project)

    @app.get("/projects/{project_id}")
    def read_project(project_id: UUID, scope: SQLiteStore = Depends(authorized_store)) -> ProjectStatus:
        return status_view(scope.get(project_id), scope)

    @app.get("/projects/{project_id}/execution")
    def read_execution(project_id: UUID, scope: SQLiteStore = Depends(authorized_store)) -> ExecutionOptions | None:
        saved = scope.get_execution(project_id)
        if saved is None:
            return None
        return ExecutionOptions.model_validate({key: value for key, value in saved.items() if key != "runtime_id"})

    @app.post("/projects/{project_id}/start", status_code=status.HTTP_202_ACCEPTED)
    def start_project(
        project_id: UUID, options: ExecutionOptions, background_tasks: BackgroundTasks,
        scope: SQLiteStore = Depends(authorized_store),
    ) -> ProjectStatus:
        project = scope.get(project_id)
        if runtime is None:
            raise HTTPException(status_code=503, detail=f"{unavailable.public_message} La solicitud sigue guardada.")
        bindings = runtime
        if profile is AccessProfile.MULTIUSER:
            bindings = replace(
                runtime,
                resources=tuple(item for item in runtime.resources if item.project_id == project_id),
                systems=tuple(item for item in runtime.systems if item.project_id == project_id),
            )
        agents = bindings.agents_for(project, options)
        reserved = scope.reserve_execution(project_id, {**options.canonical(), "runtime_id": bindings.runtime_id})
        background_tasks.add_task(
            _run_in_background, Orchestrator(scope, agents, runtime_id=bindings.runtime_id), project_id,
        )
        return status_view(reserved, scope)

    @app.get("/projects/{project_id}/events")
    def read_events(
        project_id: UUID, page: Annotated[EventPage, Query()], scope: SQLiteStore = Depends(authorized_store),
    ) -> list[ProjectEvent]:
        return scope.events(project_id, after=page.after, limit=page.limit)

    @app.get("/projects/{project_id}/findings")
    def read_findings(project_id: UUID, scope: SQLiteStore = Depends(authorized_store)) -> ProjectFindings:
        project = scope.get(project_id)
        analysis = _recorded_output(project, AgentRole.ANALYST, Analysis)
        report = _recorded_output(project, AgentRole.RESEARCHER, ResearchReport)
        design = _recorded_output(project, AgentRole.ARCHITECT, Blueprint)
        verifier = project.results.get(AgentRole.VALIDATOR)
        validation = verifier.validation if verifier else None
        security = validation.security if validation else None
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
                acceptance_criteria=design.acceptance_criteria, security_profile=design.security_profile,
            ) if design else None,
            validation_checks=(
                validation.checks if project.stage is Stage.FAILED and validation else []
            ),
            security=SecurityReport(controls=security.controls) if security else None,
            scans=tuple(
                ScanSummary(
                    tool=scan.tool, status=scan.status, required=scan.required,
                    version=scan.version, evidence=scan.evidence, findings=scan.findings,
                ) for scan in security.scans
            ) if security else (),
        )

    @app.get("/projects/{project_id}/result")
    def read_result(project_id: UUID, scope: SQLiteStore = Depends(authorized_store)) -> ProjectResult:
        return get_project_result(scope.get(project_id))

    @app.get("/projects/{project_id}/delivery")
    def read_delivery(project_id: UUID, scope: SQLiteStore = Depends(authorized_store)) -> Delivery:
        project = scope.get(project_id)
        approved = get_project_result(project)
        design = _recorded_output(project, AgentRole.ARCHITECT, Blueprint)
        verifier = project.results.get(AgentRole.VALIDATOR)
        security = verifier.validation.security if verifier and verifier.validation else None
        digests = security.artifact_digests if security else {}
        downloads = approved_resolver(project.id, scope) is not None
        return Delivery(
            project_id=project.id,
            criteria=design.acceptance_criteria if design else [],
            checks=verifier.validation.checks if verifier and verifier.validation else [],
            security=security,
            artifacts=[
                DeliveryArtifact(
                    ref=ref,
                    download_url=(
                        f"/projects/{project.id}/artifacts/{index}"
                        if downloads and (profile is AccessProfile.LOCAL or ref in digests) else None
                    ),
                )
                for index, ref in enumerate(approved.artifact_refs)
            ],
        )

    @app.get("/projects/{project_id}/artifacts/{index}", response_class=Response)
    def download_artifact(
        project_id: UUID, index: Annotated[int, HTTPPath(ge=0)], scope: SQLiteStore = Depends(authorized_store),
    ) -> Response:
        project = scope.get(project_id)
        approved = get_project_result(project)
        if index >= len(approved.artifact_refs):
            raise HTTPException(status_code=404, detail="Artefacto aprobado no encontrado.")
        reference = approved.artifact_refs[index]
        resolve = approved_resolver(project_id, scope)
        if resolve is None:
            raise HTTPException(status_code=503, detail="El runtime autorizado no proporciona esta descarga.")
        validation = project.results[AgentRole.VALIDATOR].validation
        security = validation.security if validation else None
        expected = security.artifact_digests.get(reference) if security else None
        if expected is None and (security is not None or profile is AccessProfile.MULTIUSER):
            raise HTTPException(status_code=502, detail="La entrega no tiene un sello verificable para este archivo.")
        try:
            with scope._worker_scope(project_id):
                artifact = resolve(project_id, reference)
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
        if expected is not None and expected != sha256(artifact.content).hexdigest():
            raise HTTPException(status_code=502, detail="El archivo no coincide con la entrega validada.")
        scope.audit_download(project_id)
        return Response(
            artifact.content, media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="{artifact.filename}"',
                "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox; default-src 'none'",
                "Cache-Control": "no-store",
            },
        )

    @app.post("/projects/{project_id}/cancel")
    def cancel_project(project_id: UUID, scope: SQLiteStore = Depends(authorized_store)) -> ProjectStatus:
        return status_view(scope.cancel(project_id), scope)

    return app


def create_default_app() -> FastAPI:
    profile = default_access_profile()
    token = environ.get("TIMBA_API_TOKEN", "") if profile is AccessProfile.LOCAL else None
    if token is not None and not API_TOKEN.fullmatch(token):
        raise ValueError("TIMBA_API_TOKEN debe contener entre 32 y 128 caracteres en formato base64url.")
    store = SQLiteStore(default_database_path())
    if profile is AccessProfile.LOCAL:
        try:
            store.require_local()
        except IdentityDenied as exc:
            raise ValueError(str(exc)) from None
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
    return create_app(store, runtime=runtime, runtime_error=runtime_error, api_token=token, profile=profile)
