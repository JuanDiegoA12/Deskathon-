"""Operator-selected local demo composition over Juan's existing runtime."""

from dataclasses import dataclass, replace
from importlib import import_module
from os import environ

from .contracts import BuildRequest, BuildResponse
from .m05_criteria import CriterionProbe, CriterionTestRunner
from .runtime.deployment import create_local_runtime
from .runtime.local_builder import OllamaBuildRunner
from .runtime.models import Ollama
from .specialized import Blueprint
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
        "qwen2.5-coder:3b", context_tokens=8192, development_max_tokens=2048,
    )
    runner = OllamaBuildRunner(
        original.store, coder, modular=True, max_seconds=1800, project_store=original.project_store,
    )
    return replace(
        base, build=replace(base.build, runner=_PlanBoundRunner(runner, verifier), validator=verifier),
        test=verifier, acceptance_catalog=verifier.acceptance_catalog(),
        security_by_format=verifier.security_by_format(), design_coverage=verifier.coverage_issues,
        build_timeout_seconds=runner.max_seconds,
    )
