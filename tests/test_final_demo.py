from dataclasses import replace
import json

import pytest

from tests.acceptance.ats_probes import ats_probes
from tests.acceptance.csv_duplicates_probes import csv_duplicates_probes
from tests.test_m04 import runtime
from timba import final_demo
from timba.contracts import AgentResult, AgentRole, BuildRequest, BuildResponse, Stage, operation_id_for
from timba.m05_criteria import CriterionTestRunner
from timba.runtime.deployment import _ProjectLocalBuild
from timba.security import profile_for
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
    store = SQLiteStore(tmp_path / "workspace.sqlite3")
    legacy = CriterionTestRunner(None, None, None, store, probes=ats_probes(), require_security=True)
    base = runtime()
    base = replace(base, build=_ProjectLocalBuild(base.build, store, base.runtime_id, legacy), test=legacy)
    monkeypatch.setenv("TIMBA_FINAL_PROBES_FACTORY", "tests.acceptance.csv_duplicates_probes:csv_duplicates_probes")
    monkeypatch.setattr(final_demo, "create_local_runtime", lambda: base)

    configured = final_demo.create_runtime()
    criteria = configured.acceptance_catalog["cli"]
    design = Blueprint(
        format="cli", approach="build", summary="Verificación de selección",
        deliverables=["app.py"], acceptance_criteria=list(criteria),
    )

    assert [criterion.id for criterion in criteria] == ["CSV_DUPLICADOS"]
    assert configured.test.coverage_issues(design) == []
    assert configured.test.runtime_id == configured.runtime_id
    assert configured.build.runner.runner.project_store is store
    assert configured.build_timeout_seconds == 1800
    assert [criterion.id for criterion in legacy.acceptance_catalog()["cli"]] == ["ATS_RECONCILIACION"]

    design = design.model_copy(update={"security_profile": profile_for(
        design.format, public=False, extra=configured.security_by_format["cli"],
    )})
    project = store.create("Contar repeticiones CSV")
    store.reserve_execution(project.id, {"runtime_id": configured.runtime_id, "authorize_external_model": False,
                                        "authorize_external_runners": False})
    store.transition(store.get(project.id), Stage.BUILDING, "fixture", changes={"results": {
        AgentRole.ARCHITECT: AgentResult(
            role=AgentRole.ARCHITECT, ok=True, outputs=design.model_dump(mode="json"),
            operation_id=operation_id_for(project.id, Stage.DESIGNING, 0),
        ),
    }})

    def inspect_specification(request):
        frozen = store.get_validation_plan(project.id)
        assert list(frozen["plan"]["cases"]) == ["CSV_DUPLICADOS"]
        public = request.model_dump_json()
        protected = [case.model_dump(mode="json") for case in csv_duplicates_probes()[0].cases]
        assert frozen["plan"]["cases"]["CSV_DUPLICADOS"] == protected
        assert all(json.dumps(case["args"][1])[1:-1] not in public for case in protected)
        assert "ATS_RECONCILIACION" not in public
        assert "roble" not in public and "secreto-sintetico" not in public
        return BuildResponse(artifact_refs=["fixture"])

    monkeypatch.setattr(configured.build.runner.runner, "build", inspect_specification)
    assert configured.build.build(BuildRequest(
        project_id=project.id, operation_id=operation_id_for(project.id, Stage.BUILDING, 0),
        specification={"blueprint": design.model_dump(mode="json")},
    )).artifact_refs == ["fixture"]
