"""Validate candidate behavior with operator-authored cases inside the runtime sandbox."""

from collections.abc import Iterable
from pathlib import Path
from time import monotonic
from typing import Annotated, Protocol
from uuid import UUID, uuid5

from pydantic import Field, ValidationError

from timba.contracts import (
    AgentRole, Contract, ErrorCode, Stage, TestRequest, TestRunner, Text, ValidationResult,
    operation_id_for,
)
from timba.runtime.artifacts import ArtifactStore, safe_path
from timba.runtime.core import Operations, failure, remaining
from timba.runtime.process import ProcessResult
from timba.specialized import Blueprint, SoftwareFormat
from timba.storage import ProjectNotFound, SQLiteStore


class ProbeCase(Contract):
    """A trusted Python CLI invocation with exact expected process observations."""

    name: Text
    entrypoint: Text
    args: tuple[str, ...] = ()
    stdout: str = ""
    stderr: str = ""
    exit_code: Annotated[int, Field(ge=0, le=124)] = 0


class CriterionProbe(Contract):
    """Cases that the operator has reviewed for one specific acceptance criterion."""

    description: Text
    verification: Text
    cases: Annotated[tuple[ProbeCase, ...], Field(min_length=1)]
    format: SoftwareFormat = SoftwareFormat.CLI


class Sandbox(Protocol):
    def run(self, workspace: Path, args: list[str], timeout: float) -> ProcessResult: ...


class CriterionTestRunner:
    def __init__(
        self, validator: TestRunner, store: ArtifactStore, sandbox: Sandbox,
        project_store: SQLiteStore, probes: Iterable[CriterionProbe] = (),
    ):
        self.validator = validator
        self.store = store
        self.sandbox = sandbox
        self.project_store = project_store
        self.operations = Operations()
        self.probes: dict[tuple[SoftwareFormat, str, str], CriterionProbe] = {}
        for probe in probes:
            key = (probe.format, probe.description, probe.verification)
            if key in self.probes:
                raise ValueError("Hay una sonda duplicada para el mismo criterio.")
            self.probes[key] = probe

    def test(self, request: TestRequest) -> ValidationResult:
        deadline = monotonic() + request.timeout_seconds
        blueprint = self._bound_blueprint(request)
        return self.operations.run(
            request, request.operation_id, deadline, lambda: self._test(request, blueprint, deadline),
        )

    def _bound_blueprint(self, request: TestRequest) -> Blueprint:
        try:
            state = self.project_store.get(request.project_id)
        except ProjectNotFound:
            raise failure(ErrorCode.INVALID_INPUT, "El proyecto no tiene un intento de validación.") from None
        if state.stage == Stage.CANCELLED:
            raise failure(ErrorCode.CANCELLED, "Proyecto cancelado.")
        candidate_stage = Stage.REPAIRING if state.repairs else Stage.BUILDING
        candidate_role = AgentRole.REPAIRER if state.repairs else AgentRole.BUILDER
        candidate = state.results.get(candidate_role)
        if (
            state.stage != Stage.VALIDATING
            or request.operation_id != operation_id_for(state.id, Stage.VALIDATING, state.repairs)
            or candidate is None or not candidate.ok or candidate.role != candidate_role
            or candidate.operation_id != operation_id_for(state.id, candidate_stage, state.repairs)
            or request.artifact_refs != candidate.artifact_refs
        ):
            raise failure(ErrorCode.INVALID_INPUT, "La validación no corresponde al intento y artefactos vigentes.")
        architect = state.results.get(AgentRole.ARCHITECT)
        if architect is None or not architect.ok or architect.role != AgentRole.ARCHITECT:
            raise failure(ErrorCode.INVALID_OUTPUT, "El proyecto no tiene un blueprint verificable.")
        try:
            return Blueprint.model_validate(architect.outputs)
        except ValidationError:
            raise failure(ErrorCode.INVALID_OUTPUT, "El proyecto no tiene un blueprint verificable.") from None

    def _check_cancelled(self, project_id: UUID) -> None:
        if self.project_store.get(project_id).stage == Stage.CANCELLED:
            raise failure(ErrorCode.CANCELLED, "Proyecto cancelado.")

    def _test(self, request: TestRequest, blueprint: Blueprint, deadline: float) -> ValidationResult:
        cases_by_criterion = {}
        missing = []
        for criterion in blueprint.acceptance_criteria:
            probe = self.probes.get((blueprint.format, criterion.description, criterion.verification))
            if probe is None:
                missing.append(f"{criterion.id}: sin casos de prueba autorizados para este criterio.")
            else:
                cases_by_criterion[criterion.id] = probe.cases
        if missing:
            return ValidationResult(passed=False, checks=missing)

        # Keep the delegate request stable on retry and leave time for the criterion cases.
        base_timeout = request.timeout_seconds / 2
        if remaining(deadline) <= base_timeout:
            raise failure(ErrorCode.TIMEOUT, "Tiempo de validación agotado.", True)
        base_request = request.model_copy(update={
            "operation_id": uuid5(request.operation_id, "m05-validator"),
            "timeout_seconds": base_timeout,
        }, deep=True)
        base = self.validator.test(base_request)
        self._check_cancelled(request.project_id)
        remaining(deadline)
        if not base.passed:
            return base

        workspaces = [self.store.resolve(request.project_id, ref) for ref in request.artifact_refs]
        checks = []
        problems = []
        for criterion_id, cases in cases_by_criterion.items():
            passed = []
            for case in cases:
                if all(self._matches(root, case, deadline, request.project_id) for root in workspaces):
                    passed.append(case.name)
                else:
                    problems.append(f"{criterion_id}: el caso {case.name} no produjo el resultado esperado.")
            if len(passed) == len(cases):
                names = ", ".join(passed)
                checks.append(f"{criterion_id}: casos aprobados en el sandbox ({names}).")
        if problems:
            return ValidationResult(passed=False, repairable=True, checks=problems)
        return ValidationResult(passed=True, checks=checks)

    def _matches(self, workspace: Path, case: ProbeCase, deadline: float, project_id: UUID) -> bool:
        self._check_cancelled(project_id)
        entrypoint = safe_path(workspace, case.entrypoint)
        if not entrypoint.is_file() or entrypoint.suffix != ".py":
            return False
        relative = entrypoint.relative_to(workspace).as_posix()
        command = ["python", "-E", "-s", "-B", f"./{relative}", *case.args]
        result = self.sandbox.run(workspace, command, remaining(deadline))
        self._check_cancelled(project_id)
        remaining(deadline)
        return (result.exit_code, result.stdout, result.stderr) == (case.exit_code, case.stdout, case.stderr)
