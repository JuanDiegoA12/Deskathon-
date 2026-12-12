from dataclasses import replace

import pytest

from tests.acceptance.ats_probes import ats_probes
from tests.test_m04 import runtime
from timba import final_demo
from timba.m05_criteria import CriterionProbe, CriterionTestRunner, ProbeCase
from timba.runtime.deployment import _ProjectLocalBuild
from timba.specialized import Blueprint
from timba.storage import SQLiteStore
from timba.web_runtime import RuntimeAvailabilityError


def test_final_demo_requires_explicit_operator_catalogue(monkeypatch):
    monkeypatch.delenv("TIMBA_FINAL_PROBES_FACTORY", raising=False)
    monkeypatch.setattr(final_demo, "create_local_runtime", lambda: pytest.fail("No deployment without catalogue"))

    with pytest.raises(RuntimeAvailabilityError, match="TIMBA_FINAL_PROBES_FACTORY"):
        final_demo.create_runtime()


def test_final_demo_reuses_local_composition_and_activates_modular_mode(tmp_path, monkeypatch):
    store = SQLiteStore(tmp_path / "workspace.sqlite3")
    legacy = CriterionTestRunner(None, None, None, store, probes=ats_probes(), require_security=True)
    base = runtime()
    base = replace(base, build=_ProjectLocalBuild(base.build, store, base.runtime_id, legacy), test=legacy)
    monkeypatch.setenv("TIMBA_FINAL_PROBES_FACTORY", "tests.acceptance.ats_probes:ats_probes")
    monkeypatch.setattr(final_demo, "create_local_runtime", lambda: base)

    configured = final_demo.create_runtime()

    assert configured.model is base.model
    assert configured.search is base.search
    assert configured.build.runner.runner.modular is True
    assert configured.build.runner.runner.ollama.model == "qwen2.5-coder:3b"
    assert configured.test is configured.build.runner.verifier is configured.build.validator
    assert [criterion.id for criterion in configured.acceptance_catalog["cli"]] == ["ATS_RECONCILIACION"]


def test_final_demo_selects_csv_duplicates_without_requiring_the_ats_catalogue(tmp_path, monkeypatch):
    # Catalogue marker only. Juan owns the actual protocol and expected CSV observations.
    marker = CriterionProbe(
        criterion_id="CSV_DUPLICADOS",
        description="Criterio sintético de selección",
        verification="Marcador de contrato sin ejecutar un candidato",
        cases=(ProbeCase(name="marcador", entrypoint="app.py", security_controls=("input_boundary",)),),
    )
    store = SQLiteStore(tmp_path / "workspace.sqlite3")
    legacy = CriterionTestRunner(None, None, None, store, probes=ats_probes(), require_security=True)
    base = runtime()
    base = replace(base, build=_ProjectLocalBuild(base.build, store, base.runtime_id, legacy), test=legacy)
    monkeypatch.setenv("TIMBA_FINAL_PROBES_FACTORY", "tests.test_final_demo:catalogue_marker")
    monkeypatch.setattr(final_demo, "_operator_probes", lambda _: (marker,))
    monkeypatch.setattr(final_demo, "create_local_runtime", lambda: base)

    configured = final_demo.create_runtime()
    criteria = configured.acceptance_catalog["cli"]
    design = Blueprint(
        format="cli", approach="build", summary="Verificación de selección",
        deliverables=["app.py"], acceptance_criteria=list(criteria),
    )

    assert [criterion.id for criterion in criteria] == ["CSV_DUPLICADOS"]
    assert configured.test.coverage_issues(design) == []
    assert [criterion.id for criterion in legacy.acceptance_catalog()["cli"]] == ["ATS_RECONCILIACION"]
