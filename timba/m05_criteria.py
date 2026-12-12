"""Validate candidate behavior with operator-authored cases inside the runtime sandbox."""

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from time import monotonic
from typing import Annotated, Protocol
from uuid import UUID, uuid5

from pydantic import Field, ValidationError, model_validator

from timba.contracts import (
    AgentRole, Contract, ErrorCode, JsonData, ProjectState, RuntimeFailure, ScanReport, SecurityControlId, SecurityEvidence,
    Sha256, Stage, TestRequest, TestRunner, Text, ValidationResult,
    operation_id_for,
)
from timba.m11_observations import ObservationCase, ObservationContext, ObservationRegistry, canonical_json
from timba.runtime.artifacts import ArtifactStore, safe_path
from timba.runtime.core import Operations, failure, remaining
from timba.runtime.process import ProcessResult
from timba.scanning import ScannerRegistry
from timba.specialized import AcceptanceCriterion, Blueprint, CriterionId, SoftwareFormat
from timba.security import SecurityProfile, profile_for, report_for, security_approved
from timba.storage import ProjectNotFound, SQLiteStore


class ProbeCase(Contract):
    """A trusted Python CLI invocation with exact expected process observations."""

    name: Text
    entrypoint: Text
    args: tuple[str, ...] = ()
    stdout: str = ""
    stdout_json: JsonData | None = None
    stderr: str = ""
    exit_code: Annotated[int, Field(ge=0, le=124)] = 0
    security_controls: tuple[SecurityControlId, ...] = ()


    @model_validator(mode="after")
    def one_stdout_expectation(self):
        if "artifact_integrity" in self.security_controls:
            raise ValueError("El núcleo verifica la integridad del artefacto.")
        if self.stdout and self.stdout_json is not None:
            raise ValueError("Usa texto exacto o un objeto JSON esperado para stdout.")
        return self


ValidationCase = ProbeCase | ObservationCase
CasesByCriterion = dict[str, tuple[ValidationCase, ...]]


class CriterionProbe(Contract):
    """Cases that the operator has reviewed for one specific acceptance criterion."""

    criterion_id: CriterionId | None = None
    description: Text
    verification: Text
    cases: Annotated[tuple[ValidationCase, ...], Field(min_length=1)]
    format: SoftwareFormat = SoftwareFormat.CLI


@dataclass(frozen=True)
class PlanContext:
    project_id: UUID
    brief: str
    blueprint: Blueprint


PlanProvider = Callable[[PlanContext], Iterable[CriterionProbe]]


class _ValidationPlan(Contract):
    project_id: UUID
    design_operation_id: UUID
    runtime_id: Text
    blueprint_digest: Sha256
    cases: CasesByCriterion
    capabilities: dict[str, str]
    scanner_policy_digest: Sha256


class _FrozenPlan(Contract):
    plan: _ValidationPlan
    digest: Sha256


def _digest(value: Contract) -> str:
    return sha256(canonical_json(value.model_dump(mode="json"))).hexdigest()


class Sandbox(Protocol):
    def run(self, workspace: Path, args: list[str], timeout: float) -> ProcessResult: ...


class CriterionTestRunner:
    def __init__(
        self, validator: TestRunner, store: ArtifactStore, sandbox: Sandbox,
        project_store: SQLiteStore, probes: Iterable[CriterionProbe] = (), *, require_security: bool = False,
        plan_provider: PlanProvider | None = None, runtime_id: str | None = None,
        observation_registry: ObservationRegistry | None = None, scanner_registry: ScannerRegistry | None = None,
    ):
        self.validator = validator
        self.store = store
        self.sandbox = sandbox
        self.project_store = project_store
        self.operations = Operations()
        self.require_security = require_security
        self.plan_provider = plan_provider
        self.runtime_id = runtime_id
        self.observations = observation_registry if observation_registry is not None else ObservationRegistry()
        self.scanners = scanner_registry if scanner_registry is not None else ScannerRegistry()
        self._security_by_format: dict[SoftwareFormat, set[SecurityControlId]] = {}
        self.legacy_probes: dict[tuple[SoftwareFormat, str, str], CriterionProbe] = {}
        self.authorized_probes: dict[SoftwareFormat, dict[str, CriterionProbe]] = {}
        for probe in probes:
            self._security_by_format.setdefault(probe.format, set()).update(
                control for case in probe.cases for control in case.security_controls
            )
            if probe.criterion_id is None:
                key = (probe.format, probe.description, probe.verification)
                if key in self.legacy_probes:
                    raise ValueError("Hay una sonda duplicada para el mismo criterio.")
                self.legacy_probes[key] = probe
                continue
            by_id = self.authorized_probes.setdefault(probe.format, {})
            key_id = probe.criterion_id.casefold()
            if key_id in by_id:
                raise ValueError("Hay una sonda duplicada para el mismo formato e ID.")
            by_id[key_id] = probe
        if self.legacy_probes and self.authorized_probes:
            raise ValueError("Usa un catálogo de IDs o sondas antiguas dentro de un despliegue.")
        if plan_provider is not None and (not runtime_id or self.legacy_probes or self.authorized_probes):
            raise ValueError("Un proveedor de planes requiere un runtime identificado y su propio catálogo.")
        if scanner_registry is not None and not require_security:
            raise ValueError("El escaneo requiere la validación de seguridad del candidato.")

    def acceptance_catalog(self) -> dict[SoftwareFormat, tuple[AcceptanceCriterion, ...]]:
        return {
            format: tuple(
                AcceptanceCriterion(id=probe.criterion_id, description=probe.description, verification=probe.verification)
                for probe in probes.values()
            )
            for format, probes in self.authorized_probes.items()
        }

    def security_by_format(self) -> dict[SoftwareFormat, tuple[SecurityControlId, ...]]:
        return {format: tuple(sorted(ids)) for format, ids in self._security_by_format.items()}

    def _profile(self, blueprint: Blueprint, cases: CasesByCriterion) -> SecurityProfile:
        recorded = blueprint.security_profile
        extra = {control for observations in cases.values() for case in observations for control in case.security_controls}
        if recorded:
            extra.update(recorded.required_ids)
        return profile_for(blueprint.format, public=False, extra=tuple(sorted(extra)))

    def test(self, request: TestRequest) -> ValidationResult:
        deadline = monotonic() + request.timeout_seconds
        blueprint = self._bound_blueprint(request)
        if self.runtime_id is None:
            cases, missing = self._select_cases(blueprint)
        else:
            plan = self._read_plan(request.project_id, blueprint)
            if plan is None:
                raise failure(ErrorCode.VALIDATION_FAILED, "El proyecto no tiene un plan de aceptación fijado.")
            cases, missing = plan.cases, []
        return self.operations.run(
            request, request.operation_id, deadline, lambda: self._test(request, blueprint, cases, missing, deadline),
        )

    def authorize_plan(self, project_id: UUID, blueprint: Blueprint) -> None:
        """Freeze operator expectations before sending a specification to the builder."""
        if self.runtime_id is None:
            raise failure(ErrorCode.INVALID_INPUT, "El plan de aceptación requiere un runtime identificado.")
        project = self.project_store.get(project_id)
        if project.stage == Stage.CANCELLED:
            raise failure(ErrorCode.CANCELLED, "Proyecto cancelado.")
        if project.stage not in (Stage.BUILDING, Stage.REPAIRING) or self._registered_blueprint(project) != blueprint:
            raise failure(ErrorCode.INVALID_INPUT, "El plan no corresponde al diseño registrado de la construcción.")
        if self._read_plan(project_id, blueprint) is not None:
            return
        if self.plan_provider is None:
            cases, missing = self._select_cases(blueprint)
            authorized = {item.id.casefold(): item for item in self.acceptance_catalog().get(blueprint.format, ())}
            missing.extend(
                f"{item.id}: la definición no corresponde al catálogo autorizado."
                for item in blueprint.acceptance_criteria
                if item.id.casefold() in authorized and item != authorized[item.id.casefold()]
            )
        else:
            cases, missing = self._project_cases(project, blueprint)
        capabilities, unavailable = self._capability_revisions(blueprint.format, cases)
        missing.extend(unavailable)
        if self.require_security:
            missing.extend(self._missing_security(self._profile(blueprint, cases), cases))
        if missing:
            raise failure(ErrorCode.VALIDATION_FAILED, " ".join(missing))
        plan = _ValidationPlan(
            project_id=project_id, design_operation_id=operation_id_for(project_id, Stage.DESIGNING, 0),
            runtime_id=self.runtime_id, blueprint_digest=_digest(blueprint), cases=cases, capabilities=capabilities,
            scanner_policy_digest=self.scanners.policy_digest(),
        )
        frozen = _FrozenPlan(plan=plan, digest=_digest(plan)).model_dump(mode="json")
        stored = self.project_store.freeze_validation_plan(project_id, frozen)
        self._checked_plan(stored, project_id, blueprint)

    def _project_cases(self, project: ProjectState, blueprint: Blueprint) -> tuple[CasesByCriterion, list[str]]:
        try:
            context = PlanContext(project.id, project.brief, blueprint.model_copy(deep=True))
            probes = tuple(
                CriterionProbe.model_validate(probe.model_dump()) for probe in self.plan_provider(context)
            )
        except Exception:
            raise failure(ErrorCode.INVALID_OUTPUT, "El proveedor autorizado no pudo generar un plan verificable.") from None
        approved = {probe.criterion_id: probe for probe in probes if probe.format == blueprint.format}
        expected = {criterion.id: criterion for criterion in blueprint.acceptance_criteria}
        if len(approved) != len(probes) or approved.keys() != expected.keys() or any(
            (probe.description, probe.verification) != (expected[key].description, expected[key].verification)
            for key, probe in approved.items()
        ):
            return {}, ["El plan del proyecto debe cubrir los criterios autorizados del diseño sin alterar su definición."]
        return {key: probe.cases for key, probe in approved.items()}, []

    def _read_plan(self, project_id: UUID, blueprint: Blueprint) -> _ValidationPlan | None:
        settings = self.project_store.get_execution(project_id)
        if self.runtime_id is None or not settings or settings.get("runtime_id") != self.runtime_id:
            raise failure(ErrorCode.INVALID_INPUT, "El plan de aceptación no corresponde a la ejecución autorizada.")
        try:
            stored = self.project_store.get_validation_plan(project_id)
        except (ValueError, RecursionError):
            raise failure(ErrorCode.VALIDATION_FAILED, "El plan de aceptación registrado fue alterado.") from None
        return self._checked_plan(stored, project_id, blueprint) if stored is not None else None

    def _checked_plan(self, stored: JsonData, project_id: UUID, blueprint: Blueprint) -> _ValidationPlan:
        try:
            frozen = _FrozenPlan.model_validate(stored)
            plan = frozen.plan
            digest = _digest(plan)
        except (ValueError, RecursionError):
            raise failure(ErrorCode.VALIDATION_FAILED, "El plan de aceptación registrado fue alterado.") from None
        if (
            frozen.digest != digest or plan.project_id != project_id or plan.runtime_id != self.runtime_id
            or plan.design_operation_id != operation_id_for(project_id, Stage.DESIGNING, 0)
            or plan.blueprint_digest != _digest(blueprint)
            or plan.cases.keys() != {item.id for item in blueprint.acceptance_criteria}
            or not all(plan.cases.values())
        ):
            raise failure(ErrorCode.VALIDATION_FAILED, "El plan de aceptación registrado fue alterado.")
        capabilities, unavailable = self._capability_revisions(blueprint.format, plan.cases)
        if plan.scanner_policy_digest != self.scanners.policy_digest():
            raise failure(ErrorCode.VALIDATION_FAILED, "Cambió la política de escaneo del plan autorizado.")
        if unavailable or capabilities != plan.capabilities:
            raise failure(ErrorCode.UNAVAILABLE, "Cambió la disponibilidad de una capacidad del plan autorizado.")
        return plan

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
        return self._registered_blueprint(state)

    @staticmethod
    def _registered_blueprint(project: ProjectState) -> Blueprint:
        architect = project.results.get(AgentRole.ARCHITECT)
        if (
            architect is None or not architect.ok or architect.role != AgentRole.ARCHITECT
            or architect.operation_id != operation_id_for(project.id, Stage.DESIGNING, 0)
        ):
            raise failure(ErrorCode.INVALID_OUTPUT, "El proyecto no tiene un blueprint verificable.")
        try:
            return Blueprint.model_validate(architect.outputs)
        except ValidationError:
            raise failure(ErrorCode.INVALID_OUTPUT, "El proyecto no tiene un blueprint verificable.") from None

    def _check_cancelled(self, project_id: UUID) -> None:
        if self.project_store.get(project_id).stage == Stage.CANCELLED:
            raise failure(ErrorCode.CANCELLED, "Proyecto cancelado.")

    def _select_cases(self, blueprint: Blueprint) -> tuple[CasesByCriterion, list[str]]:
        cases_by_criterion = {}
        missing = []
        authorized = self.authorized_probes.get(blueprint.format, {})
        for criterion in blueprint.acceptance_criteria:
            if self.authorized_probes:
                probe = authorized.get(criterion.id.casefold())
            else:
                probe = self.legacy_probes.get((blueprint.format, criterion.description, criterion.verification))
            if probe is None:
                missing.append(f"{criterion.id}: requiere validación adicional. No hay una sonda autorizada.")
            else:
                cases_by_criterion[criterion.id] = probe.cases
        selected = {criterion.id.casefold() for criterion in blueprint.acceptance_criteria}
        missing.extend(
            f"{probe.criterion_id}: requiere validación adicional. El blueprint omitió un criterio obligatorio."
            for key, probe in authorized.items() if key not in selected
        )
        return cases_by_criterion, missing

    def coverage_issues(self, blueprint: Blueprint) -> list[str]:
        if self.plan_provider is not None:
            return []
        cases_by_criterion, missing = self._select_cases(blueprint)
        _, unavailable = self._capability_revisions(blueprint.format, cases_by_criterion)
        missing.extend(unavailable)
        if self.require_security:
            missing.extend(self._missing_security(self._profile(blueprint, cases_by_criterion), cases_by_criterion))
        return missing

    def _capability_revisions(self, format: SoftwareFormat, cases: CasesByCriterion) -> tuple[dict[str, str], list[str]]:
        revisions = {}
        unavailable = []
        for criterion_id, observations in cases.items():
            for case in observations:
                if isinstance(case, ObservationCase):
                    revision = self.observations.revision(case, format)
                    if revision is None:
                        unavailable.append(f"{criterion_id}: capacidad {case.capability} no disponible en el formato.")
                    else:
                        revisions[case.capability] = revision
        return revisions, unavailable

    @staticmethod
    def _missing_security(profile: SecurityProfile, cases_by_criterion: CasesByCriterion) -> list[str]:
        covered = {"artifact_integrity"}
        covered.update(
            control for cases in cases_by_criterion.values() for case in cases for control in case.security_controls
        )
        return [
            f"{control}: falta una sonda de seguridad independiente autorizada."
            for control in sorted(profile.required_ids - covered)
        ]

    def _seals(self, request: TestRequest, workspaces: list[Path], deadline: float) -> dict[str, str]:
        from .m05_artifacts import artifact_zip

        digests = {}
        for ref, root in zip(request.artifact_refs, workspaces, strict=True):
            self._check_cancelled(request.project_id)
            remaining(deadline)
            try:
                content = artifact_zip(root)
            except (OSError, RuntimeFailure, ValueError):
                raise ValueError("El candidato no cumple la política de archivos.") from None
            digests[ref] = sha256(content).hexdigest()
        return digests

    def _test(
        self, request: TestRequest, blueprint: Blueprint, cases_by_criterion: CasesByCriterion,
        missing: list[str], deadline: float,
    ) -> ValidationResult:
        profile = self._profile(blueprint, cases_by_criterion) if self.require_security else None
        observations: dict[SecurityControlId, SecurityEvidence] = {}
        capabilities, unavailable = self._capability_revisions(blueprint.format, cases_by_criterion)
        missing = [*missing, *unavailable]
        if profile:
            missing.extend(self._missing_security(profile, cases_by_criterion))
        if missing:
            return ValidationResult(
                passed=False, checks=missing, security=report_for(profile, observations, {}) if profile else None,
            )
        sealed = profile is not None or bool(capabilities)
        seals = {}
        if sealed:
            workspaces = [self.store.resolve(request.project_id, ref) for ref in request.artifact_refs]
            try:
                seals = self._seals(request, workspaces, deadline)
            except (OSError, ValueError):
                report = report_for(profile, {"artifact_integrity": _record_integrity(False)}, {}) if profile else None
                return ValidationResult(
                    passed=False, repairable=True,
                    checks=["El candidato no cumple las condiciones de integridad y descarga."],
                    security=report,
                )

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
            if profile:
                return base.model_copy(update={"security": report_for(profile, observations, {})})
            return base

        if not sealed:
            workspaces = [self.store.resolve(request.project_id, ref) for ref in request.artifact_refs]
        checks = []
        problems = []
        for criterion_id, cases in cases_by_criterion.items():
            passed = []
            for index, case in enumerate(cases):
                matched = all(
                    self._match_case(request, blueprint.format, ref, root, seals, criterion_id, index, case, deadline)
                    for ref, root in zip(request.artifact_refs, workspaces, strict=True)
                )
                if matched:
                    passed.append(case.name)
                else:
                    problems.append(f"{criterion_id}: el caso {case.name} no produjo el resultado esperado.")
                if profile:
                    for control in case.security_controls:
                        previous = observations.get(control)
                        if previous is None or previous.result == "passed" and not matched:
                            observations[control] = SecurityEvidence(
                                control_id=control, applicable=True, severity="high",
                                result="passed" if matched else "failed",
                                evidence=(f"Sonda autorizada del criterio {criterion_id}: {case.name}."),
                                limitation="La observación cubre el caso y la versión evaluados.",
                            )
            if len(passed) == len(cases):
                names = ", ".join(passed)
                checks.append(f"{criterion_id}: casos aprobados mediante observación independiente ({names}).")
        report = None
        scans = ()
        if profile:
            scans = self.scanners.audit(request, seals, remaining(deadline))
        if sealed:
            try:
                unchanged = self._seals(request, workspaces, deadline) == seals
            except (OSError, ValueError):
                unchanged = False
            if profile:
                observations["artifact_integrity"] = _record_integrity(unchanged)
                report = report_for(profile, observations, seals if unchanged else {})
                report = report.model_copy(update={"scans": scans})
            if not unchanged:
                return ValidationResult(
                    passed=False, checks=["El candidato cambió durante la validación."], security=report,
                )
        blocked = [scan for scan in scans if scan.blocks]
        if blocked:
            return ValidationResult(
                passed=False, repairable=all(scan.status == "failed" for scan in blocked),
                checks=[*problems, *_scan_checks(blocked)], security=report,
            )
        if profile:
            if not problems and not security_approved(profile, report, request.artifact_refs):
                return ValidationResult(
                    passed=False, checks=["Falta evidencia independiente obligatoria de seguridad."], security=report,
                )
        if problems:
            return ValidationResult(passed=False, repairable=True, checks=problems, security=report)
        return ValidationResult(passed=True, checks=checks, security=report)

    def _match_case(
        self, request: TestRequest, format: SoftwareFormat, ref: str, workspace: Path, seals: dict[str, str],
        criterion_id: str, index: int, case: ValidationCase, deadline: float,
    ) -> bool:
        if isinstance(case, ProbeCase):
            return self._matches(workspace, case, deadline, request.project_id)
        self._check_cancelled(request.project_id)
        context = ObservationContext(
            operation_id=uuid5(request.operation_id, f"observation:{criterion_id}:{index}:{ref}"),
            project_id=request.project_id, artifact_ref=ref, artifact_digest=seals[ref],
            workspace=workspace, timeout_seconds=remaining(deadline),
        )
        matched = self.observations.matches(case, format, context)
        self._check_cancelled(request.project_id)
        remaining(deadline)
        return matched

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
        if (result.exit_code, result.stderr) != (case.exit_code, case.stderr):
            return False
        if case.stdout_json is None:
            return result.stdout == case.stdout
        try:
            observed = json.loads(result.stdout, object_pairs_hook=_unique_object)
            return json.dumps(observed, sort_keys=True, allow_nan=False) == json.dumps(
                case.stdout_json, sort_keys=True, allow_nan=False,
            )
        except (ValueError, RecursionError):
            return False


def _record_integrity(verified: bool) -> SecurityEvidence:
    return SecurityEvidence(
        control_id="artifact_integrity", applicable=True, severity="high",
        result="passed" if verified else "failed",
        evidence=("Validador técnico aprobado y huella ZIP estable." if verified else "El control de descarga falló."),
        limitation="La huella cubre los bytes exportados. El operador debe impedir escrituras concurrentes en el almacén.",
    )


def _scan_checks(scans: Iterable[ScanReport]) -> list[str]:
    checks = []
    for scan in scans:
        if scan.status == "not_run":
            checks.append(f"{scan.tool}: falta evidencia del escaneo obligatorio.")
        for finding in scan.findings:
            if finding.severity in {"high", "critical"}:
                location = finding.path or ""
                if location and finding.line is not None:
                    location = f"{location}:{finding.line}"
                checks.append(f"{scan.tool}: {finding.rule_id} {location}".strip())
    return checks


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("La salida JSON contiene claves repetidas.")
    return result
