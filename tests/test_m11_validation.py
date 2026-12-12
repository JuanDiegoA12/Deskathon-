from types import SimpleNamespace
from uuid import uuid4

import pytest

from timba.contracts import ErrorCode, RuntimeFailure
from timba.m11_observations import (
    Capability, ObservationCase, ObservationContext, ObservationEvidence, ObservationRegistry,
)
from timba.specialized import SoftwareFormat


def test_capability_compares_json_and_binds_evidence_to_candidate(tmp_path):
    from timba.m11_observations import FileInput, FileOutput

    case = ObservationCase(
        name="resultado exacto", capability="file",
        input=FileInput(path="report.json", media="json"),
        expected=FileOutput(value={"total": 7, "detail": [1, 2]}),
    )
    context = ObservationContext(uuid4(), uuid4(), "candidate-1", "1" * 64, tmp_path, 5)
    observed = FileOutput(value={"detail": [1, 2], "total": 7})
    returned_context = context

    def read(request, candidate):
        assert request == case.input
        assert candidate == context
        return ObservationEvidence(
            operation_id=returned_context.operation_id, project_id=returned_context.project_id,
            artifact_ref=returned_context.artifact_ref, artifact_digest=returned_context.artifact_digest,
            value=observed,
        )

    registry = ObservationRegistry((Capability("file", "1", (SoftwareFormat.CLI,), "file", read),))
    assert registry.matches(case, SoftwareFormat.CLI, context)
    observed = FileOutput(value={"detail": [2, 1], "total": 7})
    assert not registry.matches(case, SoftwareFormat.CLI, context)
    with pytest.raises(RuntimeFailure, match="no está autorizada") as error:
        registry.matches(case, SoftwareFormat.WEB_APP, context)
    assert error.value.failure.code == ErrorCode.UNAVAILABLE

    returned_context = SimpleNamespace(**dict(vars(context), artifact_ref="otra-versión"))
    with pytest.raises(RuntimeFailure, match="no corresponde") as error:
        registry.matches(case, SoftwareFormat.CLI, context)
    assert error.value.failure.code == ErrorCode.INVALID_OUTPUT


@pytest.mark.parametrize(("format", "request_data", "expected", "unexpected"), [
    (
        SoftwareFormat.WEB_APP,
        {"kind": "http", "steps": [{"path": "/report", "session": "owner"}, {"path": "/report"}]},
        {"responses": [{"status": 200, "body": {"total": 7}}, {"status": 401}]},
        {"responses": [{"status": 200, "body": {"total": 7}}, {"status": 200, "body": {"total": 7}}]},
    ),
    (
        SoftwareFormat.EXTENSION,
        {"kind": "extension", "manifest": "manifest.json"},
        {"manifest_version": 3, "permissions": ["storage"], "domains": ["https://example.invalid/*"]},
        {"manifest_version": 3, "permissions": ["storage", "tabs"], "domains": ["<all_urls>"]},
    ),
    (
        SoftwareFormat.ERP_MODULE,
        {"kind": "erp", "target": "erp-controlado", "company": "west", "actor": "analyst",
         "operation": "read", "parameters": {"company": "east"}},
        {"allowed": False, "records": [], "effects": []},
        {"allowed": True, "records": [{"company": "east"}], "effects": []},
    ),
    (
        SoftwareFormat.INTEGRATION,
        {"kind": "integration", "target": "sink",
         "requests": [{"id": "sale-7"}, {"id": "sale-7"}]},
        {"responses": ["created", "duplicate"], "destinations": ["sink"], "effects": [{"id": "sale-7"}]},
        {"responses": ["created", "created"], "destinations": ["sink"], "effects": [{"id": "sale-7"}, {"id": "sale-7"}]},
    ),
])
def test_registry_verifies_structured_observations_from_controlled_adapters(
    tmp_path, format, request_data, expected, unexpected,
):
    kind = request_data["kind"]
    case = ObservationCase.model_validate({
        "name": "resultado observable", "capability": kind, "input": request_data, "expected": {"kind": kind, **expected},
    })
    context = ObservationContext(uuid4(), uuid4(), "candidate", "1" * 64, tmp_path, 5)
    response = expected.copy()

    def observe(request, context):
        assert request == case.input
        return ObservationEvidence.model_validate({
            "operation_id": context.operation_id, "project_id": context.project_id,
            "artifact_ref": context.artifact_ref, "artifact_digest": context.artifact_digest,
            "value": {"kind": kind, **response},
        })

    registry = ObservationRegistry((Capability(kind, "1", (format,), kind, observe),))
    assert registry.matches(case, format, context)
    response = unexpected
    assert not registry.matches(case, format, context)


@pytest.mark.parametrize("path", ["../privado", "sub/../../privado", "/etc/passwd", "x\\y"])
def test_relative_outputs_cannot_address_host_paths(path):
    from timba.m11_observations import FileInput

    with pytest.raises(ValueError):
        FileInput(path=path, media="json")


def test_project_plans_are_frozen_before_build_and_vary_with_requirements(tmp_path):
    from timba.contracts import AgentResult, AgentRole, BuildRequest, Stage, operation_id_for
    from timba.m05_criteria import CriterionProbe, CriterionTestRunner, ProbeCase
    from timba.m05_runtime import ProjectOpenCode
    from timba.specialized import Blueprint
    from timba.storage import SQLiteStore

    projects = SQLiteStore(tmp_path / "projects.sqlite3")
    plan_calls = []
    build_calls = []

    def plan(context):
        plan_calls.append(context.project_id)
        criterion = context.blueprint.acceptance_criteria[0]
        return (
            CriterionProbe(
                criterion_id=criterion.id, description=criterion.description, verification=criterion.verification,
                cases=(ProbeCase(name="oracle", entrypoint="app.py", stdout=f"independent:{criterion.id}"),),
            ),
        )

    def build(request, **_kwargs):
        assert projects.get_validation_plan(request.project_id)
        assert "independent" not in request.model_dump_json()
        build_calls.append(request.project_id)

    verifier = CriterionTestRunner(None, None, None, projects, plan_provider=plan, runtime_id="revision-1")
    gate = ProjectOpenCode(
        SimpleNamespace(build=build), projects, "revision-1", plan_check=verifier.authorize_plan,
    )

    def new_request(criterion_id):
        blueprint = Blueprint(
            format="cli", approach="build", summary="Ejercicio", deliverables=["CLI"],
            acceptance_criteria=[{"id": criterion_id, "description": "Requisito", "verification": "Salida exacta"}],
        )
        project = projects.create(f"Proyecto {criterion_id}")
        projects.reserve_execution(project.id, {
            "runtime_id": "revision-1", "authorize_external_runners": True, "public_input_confirmed": True,
        })
        projects.transition(projects.get(project.id), Stage.BUILDING, "construction", changes={"results": {
            AgentRole.ARCHITECT: AgentResult(
                operation_id=operation_id_for(project.id, Stage.DESIGNING, 0), role=AgentRole.ARCHITECT, ok=True,
                outputs=blueprint.model_dump(mode="json"),
            ),
        }})
        return BuildRequest(
            project_id=project.id, operation_id=operation_id_for(project.id, Stage.BUILDING, 0),
            specification={"blueprint": blueprint.model_dump(mode="json")},
        )

    first, second = new_request("SUMA"), new_request("EXPORT")
    gate.build(first)
    gate.build(second)
    gate.build(first)
    assert build_calls == [first.project_id, second.project_id, first.project_id]
    assert plan_calls == [first.project_id, second.project_id]

    from timba.scanning import ScanBinding, ScannerRegistry

    changed = CriterionTestRunner(
        None, None, None, projects, plan_provider=plan, runtime_id="revision-1",
        require_security=True, scanner_registry=ScannerRegistry({"bandit": ScanBinding(required=True)}),
    )
    with pytest.raises(RuntimeFailure, match="política de escaneo"):
        changed.authorize_plan(first.project_id, Blueprint.model_validate(first.specification["blueprint"]))

    from contextlib import closing
    import json
    import sqlite3

    with closing(sqlite3.connect(projects.path)) as db, db:
        fixed = projects.get_validation_plan(first.project_id)
        fixed["plan"]["cases"]["SUMA"][0]["stdout"] = "expectativa modificada"
        db.execute(
            "UPDATE validation_plans SET document = ? WHERE project_id = ?",
            (json.dumps(fixed), str(first.project_id)),
        )
    with pytest.raises(RuntimeFailure, match="alterado") as error:
        gate.build(first)
    assert error.value.failure.code == ErrorCode.VALIDATION_FAILED
    assert len(build_calls) == 3
