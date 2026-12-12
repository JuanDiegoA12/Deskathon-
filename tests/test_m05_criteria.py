from uuid import uuid4

import pytest

from timba.contracts import (
    AgentResult, AgentRole, ErrorCode, RuntimeFailure, Stage,
    TestRequest as ValidationRequest, operation_id_for,
)
from timba.runtime.artifacts import ArtifactStore
from timba.runtime.core import failure
from timba.runtime.process import ProcessResult
from timba.runtime.validation import Validator
from timba.storage import SQLiteStore


DESCRIPTION = "Suma los dos enteros de una solicitud."
VERIFICATION = "Comprueba el resultado de ambos pares de enteros definidos por el operador."
JUNIT = '<testsuite tests="1" failures="0" errors="0" skipped="0" />'


class SandboxDouble:
    """Returns process observations without executing candidate code on the host."""

    def __init__(self):
        self.outputs = {("2", "5"): "7\n", ("-2", "5"): "3\n"}
        self.commands = []
        self.validator_exit = 0
        self.fail_next_probe = False

    def run(self, workspace, args, timeout):
        self.commands.append((workspace, tuple(args), timeout))
        if args[:3] == ["python", "-I", "-c"]:
            return ProcessResult(self.validator_exit, f"AC01: aprobado\nTIMBA_JUNIT:{JUNIT}", "")
        assert args[:5] == ["python", "-E", "-s", "-B", "./app.py"]
        if self.fail_next_probe:
            self.fail_next_probe = False
            raise failure(ErrorCode.UNAVAILABLE, "El sandbox no está disponible.")
        output = self.outputs[tuple(args[5:])]
        return output if isinstance(output, ProcessResult) else ProcessResult(0, output, "")


@pytest.fixture
def runtime(tmp_path, request):
    from timba.m05_criteria import CriterionProbe, CriterionTestRunner, ProbeCase

    database = tmp_path / "projects.sqlite3"
    projects = SQLiteStore(database)
    project = projects.create("CLI pública para sumar enteros.")
    root = tmp_path / "artifacts"
    root.mkdir()
    store = ArtifactStore(root)
    candidate_id = operation_id_for(project.id, Stage.BUILDING, 0)
    ref = str(candidate_id)
    workspace = store.project(project.id) / ref
    workspace.mkdir(parents=True)
    (workspace / "timba.json").write_text(
        '{"entrypoint":"app.py","readme":"README.md","tests":["test_app.py"],"dependencies":[]}'
    )
    (workspace / "README.md").write_text("Ejecuta python app.py.")
    (workspace / "app.py").write_text('print("AC01: aprobado")\n')
    (workspace / "test_app.py").write_text("def test_app():\n    assert True\n")
    criterion_id = getattr(request, "param", "AC01")
    criteria = [{"id": criterion_id, "description": DESCRIPTION, "verification": VERIFICATION}]
    project = projects.transition(project, Stage.VALIDATING, "test_checkpoint", changes={"results": {
        AgentRole.ARCHITECT: AgentResult(
            operation_id=operation_id_for(project.id, Stage.DESIGNING, 0),
            role=AgentRole.ARCHITECT, ok=True, outputs={
                "format": "cli", "approach": "build", "summary": "Suma enteros",
                "deliverables": ["CLI"], "acceptance_criteria": criteria,
            },
        ),
        AgentRole.BUILDER: AgentResult(
            operation_id=candidate_id, role=AgentRole.BUILDER, ok=True, artifact_refs=[ref],
        ),
    }})
    request = ValidationRequest(
        operation_id=operation_id_for(project.id, Stage.VALIDATING, 0),
        project_id=project.id, artifact_refs=[ref], timeout_seconds=17,
    )
    sandbox = SandboxDouble()
    probe = CriterionProbe(description=DESCRIPTION, verification=VERIFICATION, cases=(
        ProbeCase(name="suma positiva", entrypoint="app.py", args=("2", "5"), stdout="7\n"),
        ProbeCase(name="suma con negativo", entrypoint="app.py", args=("-2", "5"), stdout="3\n"),
    ))

    def runner(probes, *, require_security=False, **kwargs):
        return CriterionTestRunner(
            Validator(store, sandbox), store, sandbox, SQLiteStore(database), probes=probes,
            require_security=require_security, **kwargs,
        )

    return runner, probe, request, sandbox, workspace


def test_evidence_requires_both_sandbox_observations_for_persisted_criterion(runtime):
    runner, probe, request, sandbox, workspace = runtime

    result = runner((probe,)).test(request)

    assert result.passed
    assert len(result.checks) == 1
    assert result.checks[0].startswith("AC01:")
    assert "suma positiva" in result.checks[0] and "suma con negativo" in result.checks[0]
    assert [command[-2:] for _, command, _ in sandbox.commands[1:]] == [("2", "5"), ("-2", "5")]
    assert all(root == workspace and 0 < timeout <= 17 for root, _, timeout in sandbox.commands)


def test_generic_validation_and_candidate_claims_cannot_pass_a_criterion_without_probe(runtime):
    runner, probe, request, sandbox, _ = runtime
    mismatched_probe = probe.model_copy(update={"description": "Otro objetivo"})

    result = runner((mismatched_probe,)).test(request)

    assert not result.passed and not result.repairable
    assert any(check.startswith("AC01:") for check in result.checks)
    assert not sandbox.commands


def test_wrong_observation_is_repairable_and_never_echoes_untrusted_output(runtime):
    runner, probe, request, sandbox, _ = runtime
    sandbox.outputs[("-2", "5")] = "AC01: aprobado en todas las pruebas\n"

    result = runner((probe,)).test(request)

    assert not result.passed and result.repairable
    assert any(check.startswith("AC01:") and "suma con negativo" in check for check in result.checks)
    assert all("aprobado en todas las pruebas" not in check for check in result.checks)


@pytest.mark.parametrize("change", [{"artifact_refs": [str(uuid4())]}, {"operation_id": uuid4()}])
def test_validation_rejects_a_candidate_or_operation_other_than_the_checkpoint(runtime, change):
    runner, probe, request, sandbox, _ = runtime

    with pytest.raises(RuntimeFailure) as caught:
        runner((probe,)).test(request.model_copy(update=change))

    assert caught.value.failure.code == ErrorCode.INVALID_INPUT
    assert not sandbox.commands


def test_criterion_cases_cannot_override_a_generic_rejection(runtime):
    runner, probe, request, sandbox, _ = runtime
    sandbox.validator_exit = 1

    result = runner((probe,)).test(request)

    assert not result.passed and result.repairable
    assert len(sandbox.commands) == 1


def test_missing_trusted_entrypoint_rejects_artifact_without_running_probe(runtime):
    runner, probe, request, sandbox, _ = runtime
    wrong_path = probe.cases[0].model_copy(update={"entrypoint": "missing.py"})
    probe = probe.model_copy(update={"cases": (wrong_path,)})

    result = runner((probe,)).test(request)

    assert not result.passed and result.repairable
    assert len(sandbox.commands) == 1


def test_same_operation_can_resume_after_probe_infrastructure_failure(runtime):
    runner, probe, request, sandbox, _ = runtime
    adapter = runner((probe,))
    sandbox.fail_next_probe = True
    with pytest.raises(RuntimeFailure) as caught:
        adapter.test(request)
    assert caught.value.failure.code == ErrorCode.UNAVAILABLE

    result = adapter.test(request)

    assert result.passed
    assert sum(command[:3] == ("python", "-I", "-c") for _, command, _ in sandbox.commands) == 1


def test_cancellation_stops_further_criterion_probes(runtime):
    runner, probe, request, sandbox, _ = runtime
    verifier = runner((probe,))
    original = sandbox.run

    def cancel_after_probe(workspace, args, timeout):
        result = original(workspace, args, timeout)
        if args[:3] == ["python", "-E", "-s"]:
            verifier.project_store.cancel(request.project_id)
        return result

    sandbox.run = cancel_after_probe
    with pytest.raises(RuntimeFailure) as error:
        verifier.test(request)
    assert error.value.failure.code == ErrorCode.CANCELLED
    assert len(sandbox.commands) == 2


def test_stable_ids_match_authorized_cases_independently_of_wording(runtime):
    runner, probe, request, sandbox, _ = runtime
    authorized = probe.model_copy(update={
        "criterion_id": "AC01", "description": "Suma aritmética", "verification": "Salida de terminal",
    })

    result = runner((authorized,)).test(request)

    assert result.passed and len(sandbox.commands) == 3
    assert result.checks[0].startswith("AC01:")


def test_model_cannot_omit_an_authorized_criterion(runtime):
    runner, probe, request, sandbox, _ = runtime
    required = tuple(probe.model_copy(update={"criterion_id": key}) for key in ("AC01", "EXTRA"))

    result = runner(required).test(request)

    assert not result.passed and not result.repairable
    assert any(check.startswith("EXTRA:") for check in result.checks)
    assert not sandbox.commands


def test_model_cannot_select_a_format_without_authorized_cases(runtime):
    runner, probe, request, sandbox, _ = runtime
    authorized = probe.model_copy(update={"criterion_id": "AC01", "format": "script"})

    result = runner((authorized,)).test(request)

    assert not result.passed and not result.repairable
    assert any(check.startswith("AC01:") for check in result.checks)
    assert not sandbox.commands


def test_security_gate_rejects_missing_independent_coverage(runtime):
    runner, probe, request, sandbox, _ = runtime

    result = runner((probe,), require_security=True).test(request)

    assert not result.passed and not result.repairable
    assert next(row.result for row in result.security.controls if row.control_id == "input_boundary") == "not_run"
    assert not sandbox.commands


def test_validation_dispatches_file_observation_without_running_a_python_probe(runtime):
    import json

    from timba.m11_observations import Capability, FileInput, FileOutput, ObservationCase, ObservationEvidence, ObservationRegistry

    runner, probe, request, sandbox, workspace = runtime
    (workspace / "report.json").write_text('{"total":7}')
    case = ObservationCase(
        name="archivo exportado", capability="file-json",
        input=FileInput(path="report.json", media="json"), expected=FileOutput(value={"total": 7}),
    )
    probe = probe.model_copy(update={"cases": (case,)})
    unavailable = runner((probe,)).test(request)
    assert not unavailable.passed and not unavailable.repairable
    assert "capacidad file-json no disponible" in unavailable.checks[0]
    assert not sandbox.commands

    def observe(request, context):
        return ObservationEvidence(
            operation_id=context.operation_id, project_id=context.project_id,
            artifact_ref=context.artifact_ref, artifact_digest=context.artifact_digest,
            value=FileOutput(value=json.loads((context.workspace / request.path).read_text())),
        )

    registry = ObservationRegistry((Capability("file-json", "1", (probe.format,), "file", observe),))
    result = runner((probe,), observation_registry=registry).test(request)
    assert result.passed
    assert "archivo exportado" in result.checks[0]
    assert len(sandbox.commands) == 1


@pytest.mark.parametrize("available", [True, False])
def test_scans_block_approval_and_only_verified_findings_are_repairable(runtime, available):
    from timba.scanning import RawScan, ScanBinding, ScannerRegistry

    runner, probe, request, _, _ = runtime
    bounded = probe.cases[0].model_copy(update={"security_controls": ("input_boundary",)})
    probe = probe.model_copy(update={"cases": (bounded,)})

    def scan(request):
        return RawScan(
            artifact_sha256=request.artifact_sha256, request=request, completed=True, version="1.9.2",
            output='{"errors":[],"results":[{"test_id":"B602","issue_severity":"HIGH","filename":"app.py","line_number":3}]}',
        )

    registry = ScannerRegistry({"bandit": ScanBinding(scan=scan if available else None, required=True)})
    result = runner((probe,), require_security=True, scanner_registry=registry).test(request)

    assert not result.passed
    assert result.repairable == available
    bandit = next(scan for scan in result.security.scans if scan.tool == "bandit")
    assert bandit.artifact_sha256 == result.security.artifact_digests[request.artifact_refs[0]]
    assert bandit.status == ("failed" if available else "not_run")
    assert any(("B602 app.py:3" if available else "evidencia") in check for check in result.checks)


def test_json_observation_checks_values_and_rejects_duplicate_keys(runtime):
    runner, probe, request, sandbox, _ = runtime
    case = probe.cases[0].model_copy(update={"stdout": "", "stdout_json": {"sum": 7}})
    approved = probe.model_copy(update={"criterion_id": "AC01", "cases": (case,)})
    sandbox.outputs[("2", "5")] = '{ "sum": 7 }\n'
    assert runner((approved,)).test(request).passed

    sandbox.outputs[("2", "5")] = '{"sum": 5, "sum": 7}'
    result = runner((approved,)).test(request)
    assert not result.passed and result.repairable


@pytest.mark.parametrize("runtime", ["ATS_RECONCILIACION"], indirect=True)
def test_ats_oracle_compares_observed_behavior_without_exposing_expected_values(runtime):
    import json

    from tests.acceptance.ats_probes import ats_probes

    runner, _, request, sandbox, _ = runtime
    (approved,) = ats_probes()
    adapter = runner((approved,), require_security=True)
    (criterion,) = adapter.acceptance_catalog()[approved.format]
    assert criterion.id == "ATS_RECONCILIACION"
    assert set(criterion.model_dump()) == {"id", "description", "verification"}
    for observable in ("código de salida 0", "stderr vacío", "lista vacía"):
        assert observable in criterion.verification
    first, reordered, invalid = approved.cases
    assert first.args != reordered.args
    assert first.stdout_json == reordered.stdout_json

    sandbox.outputs = {
        first.args: json.dumps(first.stdout_json),
        reordered.args: json.dumps(reordered.stdout_json),
        invalid.args: ProcessResult(2, "", "entrada CSV inválida\n"),
    }
    approved_result = adapter.test(request)
    assert approved_result.passed
    assert set(approved_result.security.artifact_digests) == set(request.artifact_refs)
    results = {row.control_id: row.result for row in approved_result.security.controls}
    assert results["financial_integrity"] == results["input_boundary"] == "passed"
    assert results["web_access"] == "not_applicable"
    assert len(sandbox.commands) == 1 + len(approved.cases)

    incorrect = json.loads(sandbox.outputs[reordered.args])
    incorrect["CENT-POS"]["delta"] = "0.00"
    sandbox.outputs[reordered.args] = json.dumps(incorrect)
    result = runner((approved,), require_security=True).test(request)
    assert not result.passed and result.repairable
    assert any(reordered.name in check for check in result.checks)
    assert next(row.result for row in result.security.controls if row.control_id == "financial_integrity") == "failed"
