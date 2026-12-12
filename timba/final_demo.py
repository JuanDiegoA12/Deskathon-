"""Operator-selected local demo composition over Juan's existing runtime."""

from dataclasses import dataclass, replace
from functools import partial
from importlib import import_module
from os import environ

from .contracts import BuildRequest, BuildResponse, ErrorCode, RuntimeFailure
from .m05_criteria import CriterionProbe, CriterionTestRunner, ProbeCase
from .runtime.core import failure
from .runtime.deployment import create_local_runtime
from .runtime.local_builder import OllamaBuildRunner, _modular_manifest
from .runtime.models import Ollama
from .specialized import Blueprint, BlueprintDraft
from .web_runtime import RuntimeAvailabilityError, RuntimeBindings


def _operator_probes(reference: str) -> tuple[CriterionProbe, ...]:
    module, separator, attribute = reference.partition(":")
    if not module or not separator or not attribute.isidentifier():
        raise RuntimeAvailabilityError("deployment_invalid")
    try:
        probes = tuple(getattr(import_module(module), attribute)())
        if not probes or any(not isinstance(probe, CriterionProbe) for probe in probes):
            raise ValueError("Se requieren sondas autorizadas.")
    except Exception:
        raise RuntimeAvailabilityError("deployment_invalid") from None
    return probes


@dataclass(frozen=True)
class _PlanBoundRunner:
    runner: OllamaBuildRunner
    verifier: CriterionTestRunner

    def build(self, request: BuildRequest) -> BuildResponse:
        # Juan's project, operation, design and previous-candidate guards run first.
        blueprint = Blueprint.model_validate(request.specification["blueprint"])
        self.verifier.authorize_plan(request.project_id, blueprint)
        return self.runner.build(request)


def _prepare_modular_design(
    blueprint: BlueprintDraft, declared: tuple[str, ...], *, probes: tuple[CriterionProbe, ...],
) -> BlueprintDraft:
    criteria = {item.id.casefold() for item in blueprint.acceptance_criteria}
    entrypoints = {case.entrypoint for probe in probes
                   if probe.format == blueprint.format and (not probe.criterion_id or probe.criterion_id.casefold() in criteria)
                   for case in probe.cases if isinstance(case, ProbeCase)}
    if len(entrypoints) > 1:
        raise failure(ErrorCode.VALIDATION_FAILED, "Las sondas autorizadas requieren más de un punto de entrada.")
    specification = {"blueprint": blueprint.model_dump(mode="json"),
                     "user_requirements": {"deliverables": list(declared)}}
    try:
        manifest = _modular_manifest(specification, required_entrypoint=next(iter(entrypoints), None))
    except RuntimeFailure as exc:
        raise failure(ErrorCode.VALIDATION_FAILED, exc.failure.message) from None
    return blueprint.model_copy(update={"deliverables": [manifest.entrypoint, *manifest.tests, manifest.readme, "timba.json"]})


def create_runtime() -> RuntimeBindings:
    """Use one explicit trusted catalogue and the existing modular local builder."""
    reference = environ.get("TIMBA_FINAL_PROBES_FACTORY", "").strip()
    if not reference:
        raise RuntimeAvailabilityError("final_probes_missing")
    probes = _operator_probes(reference)
    base = create_local_runtime()
    original = base.test
    verifier = CriterionTestRunner(
        original.validator, original.store, original.sandbox, original.project_store,
        probes=probes, require_security=True, runtime_id=base.runtime_id,
        observation_registry=original.observations, scanner_registry=original.scanners,
    )
    coder = Ollama(
        environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        "qwen2.5-coder:3b", context_tokens=8192, development_max_tokens=3072,
    )
    runner = OllamaBuildRunner(
        original.store, coder, modular=True, max_seconds=1800, project_store=original.project_store,
        initial_source_tokens=2048,
    )
    return replace(
        base, build=replace(base.build, runner=_PlanBoundRunner(runner, verifier), validator=verifier),
        test=verifier, acceptance_catalog=verifier.acceptance_catalog(),
        security_by_format=verifier.security_by_format(), design_coverage=verifier.coverage_issues,
        build_timeout_seconds=runner.max_seconds,
        prepare_design=partial(_prepare_modular_design, probes=probes),
    )
