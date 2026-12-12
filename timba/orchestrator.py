"""Deterministic workflow over persisted project checkpoints."""

from uuid import UUID

from pydantic import ValidationError

from .agents import AgentSet
from .contracts import (
    AgentResult, AgentRole, AgentTask, ErrorCode, Failure, JsonData, ProjectState,
    RuntimeFailure, Stage, TERMINAL_STAGES, ValidationResult, operation_id_for,
)
from .security import SecurityProfile, security_approved
from .storage import ProjectConflict, SQLiteStore

NEXT_STAGE = {
    Stage.ANALYZING: Stage.RESEARCHING,
    Stage.RESEARCHING: Stage.DESIGNING,
    Stage.DESIGNING: Stage.BUILDING,
    Stage.BUILDING: Stage.VALIDATING,
    Stage.REPAIRING: Stage.VALIDATING,
}
INPUT_ROLES = {
    Stage.ANALYZING: (),
    Stage.RESEARCHING: (AgentRole.ANALYST,),
    Stage.DESIGNING: (AgentRole.ANALYST, AgentRole.RESEARCHER),
    Stage.BUILDING: (AgentRole.ANALYST, AgentRole.RESEARCHER, AgentRole.ARCHITECT),
    Stage.VALIDATING: (AgentRole.ARCHITECT,),
    Stage.REPAIRING: (AgentRole.ANALYST, AgentRole.ARCHITECT, AgentRole.VALIDATOR),
}
MAX_REPAIRS = 2


class ProjectBusy(ProjectConflict):
    pass


def _candidate(state: ProjectState) -> list[str]:
    role = AgentRole.REPAIRER if AgentRole.REPAIRER in state.results else AgentRole.BUILDER
    return state.results[role].artifact_refs


def _make_task(state: ProjectState) -> AgentTask:
    inputs: JsonData = {
        "results": {
            role.value: state.results[role].model_dump(mode="json")
            for role in INPUT_ROLES[state.stage] if role in state.results
        }
    }
    if state.stage in {Stage.VALIDATING, Stage.REPAIRING}:
        inputs["artifact_refs"] = _candidate(state)
    return AgentTask(
        operation_id=operation_id_for(state.id, state.stage, state.repairs),
        project_id=state.id,
        stage=state.stage,
        brief=state.brief,
        attempt=state.repairs,
        inputs=inputs,
    )


class Orchestrator:
    def __init__(self, store: SQLiteStore, agents: AgentSet, *, runtime_id: str | None = None):
        self.store = store
        self.agents = agents
        self.runtime_id = runtime_id

    def run(self, project_id: UUID) -> ProjectState:
        state = self.store.get(project_id)
        if state.stage in TERMINAL_STAGES:
            return state
        with self.store.execution(project_id) as acquired:
            if not acquired:
                raise ProjectBusy("El proyecto ya tiene una ejecución activa.")
            state = self.store.get(project_id)
            settings = self.store.get_execution(project_id)
            if settings is not None and (self.runtime_id is None or settings.get("runtime_id") != self.runtime_id):
                raise ProjectConflict("Reanuda este proyecto con el runtime autorizado en su solicitud de inicio.")
            try:
                if state.stage == Stage.QUEUED:
                    first = Stage.ANALYZING if self.agents.analyst is not None else Stage.RESEARCHING
                    state = self.store.transition(state, first, "stage_started")
                if state.stage in {Stage.BUILDING, Stage.REPAIRING}:
                    architect = state.results.get(AgentRole.ARCHITECT)
                    failure = self._design_failure(state, architect)
                    if failure:
                        return self._reject_design(state, architect, failure)
                while state.stage not in TERMINAL_STAGES:
                    task = _make_task(state)
                    result = self._invoke(task)
                    state = self._record(state, task, result)
                return state
            except ProjectConflict:
                state = self.store.get(project_id)
                if state.stage == Stage.CANCELLED:
                    return state
                raise

    def _invoke(self, task: AgentTask) -> AgentResult:
        def cancelled() -> bool:
            return self.store.get(task.project_id).stage == Stage.CANCELLED

        if cancelled():
            return self._failure(task, ErrorCode.CANCELLED, "Proyecto cancelado.")
        artifact_refs = tuple(task.inputs["artifact_refs"]) if task.stage == Stage.VALIDATING else ()
        try:
            agent = self.agents.for_role(task.role)
            raw = agent.run(task, is_cancelled=cancelled)
            result = AgentResult.model_validate(raw.model_dump() if isinstance(raw, AgentResult) else raw)
        except RuntimeFailure as exc:
            return AgentResult(operation_id=task.operation_id, role=task.role, ok=False, error=exc.failure)
        except TimeoutError:
            return self._failure(task, ErrorCode.TIMEOUT, "El agente excedió el tiempo permitido.")
        except (ValidationError, ValueError):
            return self._failure(task, ErrorCode.INVALID_OUTPUT, "El agente devolvió datos inválidos.")
        except Exception:
            return self._failure(task, ErrorCode.EXECUTION_FAILED, "No se pudo ejecutar el agente.")
        if task.stage == Stage.VALIDATING and task.inputs.get("artifact_refs") != list(artifact_refs):
            return self._failure(task, ErrorCode.INVALID_OUTPUT, "La validación modificó las referencias candidatas.")
        if result.operation_id != task.operation_id or result.role != task.role:
            return self._failure(task, ErrorCode.INVALID_OUTPUT, "El resultado no corresponde a la tarea.")
        return result

    @staticmethod
    def _failure(task: AgentTask, code: ErrorCode, message: str) -> AgentResult:
        return AgentResult(
            operation_id=task.operation_id, role=task.role, ok=False,
            error=Failure(code=code, message=message),
        )

    def _record(self, state: ProjectState, task: AgentTask, result: AgentResult) -> ProjectState:
        validation = result.validation
        if validation is not None and validation.passed:
            architect = state.results.get(AgentRole.ARCHITECT)
            recorded = architect.outputs.get("security_profile") if architect else None
            if recorded is not None and not self._can_approve(state, recorded, validation):
                result = result.model_copy(update={"validation": ValidationResult(
                    passed=False, checks=["Falta evidencia obligatoria de seguridad."],
                    security=validation.security,
                )})
        data: JsonData = {"role": result.role.value, "operation_id": str(task.operation_id), "attempt": task.attempt}
        changes = {"results": {**state.results, result.role: result}}
        if result.error is not None:
            if result.error.code == ErrorCode.CANCELLED:
                return self.store.cancel(state.id)
            if task.role == AgentRole.ARCHITECT and result.error.code == ErrorCode.VALIDATION_FAILED:
                return self._reject_design(state, result, result.error)
            changes["error"] = result.error
            data["error_code"] = result.error.code.value
            return self.store.transition(state, Stage.FAILED, "project_failed", data=data, changes=changes)
        if task.role == AgentRole.ANALYST and result.outputs.get("missing_indispensable"):
            changes["error"] = Failure(
                code=ErrorCode.INVALID_INPUT,
                message="Falta información indispensable para definir el proyecto.",
            )
            data["error_code"] = ErrorCode.INVALID_INPUT.value
            return self.store.transition(state, Stage.FAILED, "requirements_incomplete", data=data, changes=changes)
        if task.role == AgentRole.ARCHITECT:
            failure = self._design_failure(state, result)
            if failure:
                return self._reject_design(state, result, failure)
        if result.validation is not None:
            return self._record_validation(state, result.validation, data, changes)
        return self.store.transition(
            state, NEXT_STAGE[state.stage], "stage_completed", data=data, changes=changes
        )

    def _design_failure(self, state: ProjectState, result: AgentResult | None) -> Failure | None:
        check = self.agents.design_check
        return check(state, result) if check is not None else None

    def _reject_design(self, state: ProjectState, result: AgentResult | None, failure: Failure) -> ProjectState:
        data: JsonData = {"role": AgentRole.ARCHITECT.value, "error_code": failure.code.value, "reason": failure.message}
        changes = {"error": failure}
        if result is not None:
            data["operation_id"] = str(result.operation_id)
            changes["results"] = {**state.results, AgentRole.ARCHITECT: result}
        return self.store.transition(state, Stage.FAILED, "design_rejected", data=data, changes=changes)

    @staticmethod
    def _can_approve(state: ProjectState, recorded: object, validation: ValidationResult) -> bool:
        try:
            profile = SecurityProfile.model_validate(recorded)
        except ValidationError:
            return False
        return security_approved(profile, validation.security, _candidate(state))

    def _record_validation(
        self, state: ProjectState, validation: ValidationResult, data: JsonData, changes: dict,
    ) -> ProjectState:
        if validation.passed:
            changes["accepted_artifacts"] = _candidate(state)
            return self.store.transition(state, Stage.COMPLETED, "project_completed", data=data, changes=changes)
        if validation.repairable and state.repairs < MAX_REPAIRS:
            changes["repairs"] = state.repairs + 1
            return self.store.transition(state, Stage.REPAIRING, "repair_requested", data=data, changes=changes)
        changes["error"] = Failure(code=ErrorCode.VALIDATION_FAILED, message="La validación rechazó los artefactos.")
        data["error_code"] = ErrorCode.VALIDATION_FAILED.value
        return self.store.transition(state, Stage.FAILED, "project_failed", data=data, changes=changes)
