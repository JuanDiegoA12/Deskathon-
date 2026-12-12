from dataclasses import replace
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from tests.acceptance.ats_probes import ats_probes
from tests.acceptance.csv_duplicates_probes import csv_duplicates_probes
from tests.test_m04 import project, runtime
from tests.test_specialized import Model, Search, _PHASE6A_BRIEF
from timba import final_demo
from timba.api import create_app
from timba.contracts import AgentResult, AgentRole, BuildRequest, BuildResponse, RuntimeFailure, SearchHit, Stage, operation_id_for
from timba.m05_artifacts import ApprovedArtifactResolver
from timba.m05_criteria import CriterionTestRunner
from timba.runtime.artifacts import ArtifactStore
from timba.runtime.deployment import _ProjectLocalBuild
from timba.runtime.models import Ollama
from timba.runtime.process import ProcessResult
from timba.runtime.validation import Validator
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


def test_modular_design_resolves_catalogue_entrypoint_and_preserves_user_choice():
    probe, = csv_duplicates_probes()
    catalogue = CriterionTestRunner(None, None, None, None, probes=(probe,)).acceptance_catalog()
    design = Blueprint(format="cli", approach="build", summary="Generar una CLI",
                       deliverables=["contador.py: CLI", "tests/test_app.py: pruebas"],
                       acceptance_criteria=list(catalogue["cli"]))
    planned = final_demo._prepare_modular_design(design, (), probes=(probe,))
    assert planned.deliverables == ["app.py", "tests/test_app.py", "README.md", "timba.json"]
    with pytest.raises(RuntimeFailure, match="punto de entrada"):
        final_demo._prepare_modular_design(design, ("contador.py",), probes=(probe,))


@pytest.mark.parametrize(("repair", "truncate"), [(False, False), (True, False), (False, True)])
def test_csv_demo_pipeline_replays_first_failure_and_seals_the_served_zip(tmp_path, monkeypatch, repair, truncate):
    document = json.loads(Path(__file__).with_name("fixtures").joinpath("analysis_phase6a.json").read_text())
    draft = {key: value for key, value in document["analyst"]["outputs"].items() if key != "required_format"}
    model = Model(
        draft, {"queries": [{"category": "documentation", "topics": ["CSV"]}]},
        {"format": "cli", "approach": "build", "summary": "Aplicación local CLI para detectar claves repetidas",
         "evidence_refs": [1], "criterion_ids": ["CSV_DUPLICADOS"],
         "deliverables": ["contador.py: aplicación CLI", "test_contador.py: pruebas", "Guia.md: instrucciones"]},
    )
    projects = SQLiteStore(tmp_path / "projects.sqlite3")
    artifacts = ArtifactStore(tmp_path)
    probe, = csv_duplicates_probes()
    observed = []
    test_runs = []

    class SandboxDouble:
        def run(self, workspace, arguments, timeout):
            assert workspace.is_dir() and timeout > 0
            if arguments[:3] == ["python", "-I", "-c"]:
                test_runs.append(workspace)
                code = int(repair and len(test_runs) == 1)
                return ProcessResult(code, f'TIMBA_JUNIT:<testsuites><testsuite tests="1" failures="{code}" '
                                     'errors="0" skipped="0"/></testsuites>', "")
            assert arguments[:5] == ["python", "-E", "-s", "-B", "./app.py"]
            case = next(case for case in probe.cases if list(case.args) == arguments[5:])
            observed.append(case.name)
            stdout = case.stdout if case.stdout_json is None else json.dumps(case.stdout_json)
            return ProcessResult(case.exit_code, stdout, case.stderr)

    sandbox = SandboxDouble()
    verifier = CriterionTestRunner(Validator(artifacts, sandbox), artifacts, sandbox, projects,
                                   probes=ats_probes(), require_security=True)
    search = Search([SearchHit(title="Documentación CSV", url="https://example.invalid/csv")])
    base = replace(runtime(model=model), search=search, test=verifier, public_search_topics=("CSV",),
                   artifact_resolver=ApprovedArtifactResolver(projects, artifacts))
    base = replace(base, build=_ProjectLocalBuild(base.build, projects, base.runtime_id, verifier))
    payloads = []

    def builder_transport(method, url, *, timeout, headers, payload):
        if method == "GET":
            return {"models": [{"name": "qwen2.5-coder:3b", "digest":
                "f72c60cabf6237b07f6e632b2c48d533cef25eda2efbd34bed21c5e9c01e6225"}]}
        request = json.loads(payload["messages"][-1]["content"])
        payloads.append(request)
        if truncate and len(payloads) == 1:
            assert payload["options"]["num_predict"] == 2048
            return {"model": "qwen2.5-coder:3b", "done": True, "done_reason": "length",
                    "eval_count": 2048, "message": {"content": "fragmento-incompleto"}}
        if truncate and len(payloads) == 2:
            assert payload["options"]["num_predict"] == 3072
        # Inert source and a controlled sandbox response verify the pipeline, not application behavior.
        source = {"app.py": "def identity(value):\n    return value\n",
                  "tests/test_app.py": "from app import identity\n\ndef test_identity():\n    assert identity(1) == 1\n"}
        if "repair" in request:
            source["app.py"] = "def identity(value):\n    return value + 0\n"
        return {"model": "qwen2.5-coder:3b", "done": True,
                "message": {"content": json.dumps({"content": source[request["file"]]})}}

    monkeypatch.setenv("TIMBA_FINAL_PROBES_FACTORY", "tests.acceptance.csv_duplicates_probes:csv_duplicates_probes")
    monkeypatch.setattr(final_demo, "create_local_runtime", lambda: base)
    monkeypatch.setattr(final_demo, "Ollama", lambda *args, **kwargs: Ollama(*args, request=builder_transport, **kwargs))
    client = TestClient(create_app(projects, runtime=final_demo.create_runtime()))
    _, url = project(client, _PHASE6A_BRIEF)
    assert client.post(f"{url}/start", json={"public_search_topics": ["CSV"]}).status_code == 202
    state = client.get(url).json()
    assert state["stage"] == "completed", state.get("error")
    assert state["repairs"] == int(repair) and len(test_runs) == 1 + int(repair)
    assert projects.get(state["id"]).results[AgentRole.ARCHITECT].outputs["deliverables"] == [
        "app.py", "tests/test_app.py", "README.md", "timba.json",
    ]
    assert [request.query for request in search.requests] == ["CSV documentación oficial técnica"]
    expected_paths = ["app.py"] * (1 + int(truncate)) + ["tests/test_app.py"] + ["app.py"] * int(repair)
    assert [request["file"] for request in payloads] == expected_paths
    assert all(json.dumps(case.args[1])[1:-1] not in json.dumps(payloads) for case in probe.cases)
    assert observed == [case.name for case in probe.cases]

    delivery = client.get(f"{url}/delivery").json()
    item, = delivery["artifacts"]
    download = client.get(item["download_url"])
    assert download.status_code == 200
    assert sha256(download.content).hexdigest() == delivery["security"]["artifact_digests"][item["ref"]]
    with ZipFile(BytesIO(download.content)) as archive:
        assert set(archive.namelist()) == {"app.py", "tests/test_app.py", "README.md", "timba.json"}
