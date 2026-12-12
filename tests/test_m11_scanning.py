import json
from uuid import uuid4

import pytest

from timba.contracts import TestRequest as CandidateRequest
from timba.scanning import RawScan, ScanBinding, ScannerRegistry

DIGEST = "a" * 64


def candidate():
    return CandidateRequest(operation_id=uuid4(), project_id=uuid4(), artifact_refs=["candidate"])


@pytest.mark.parametrize(("tool", "payload", "rule"), [
    ("bandit", {"errors": [], "results": [
        {"test_id": "B608", "issue_severity": "HIGH", "filename": "app.py", "line_number": 2},
    ]}, "B608"),
    ("semgrep", {"errors": [], "results": [
        {"check_id": "example.sql", "path": "app.py", "start": {"line": 2}, "extra": {"severity": "ERROR"}},
    ]}, "example.sql"),
    ("pip-audit", {"dependencies": [{"name": "example", "version": "1.0", "vulns": [{"id": "CVE-2026-1234"}]}]}, "CVE-2026-1234"),
    ("gitleaks", [{"RuleID": "synthetic-rule", "File": "../outside", "StartLine": 2, "Secret": "redacted-value"}], "synthetic-rule"),
])
def test_registry_normalizes_findings_without_raw_scanner_data(tool, payload, rule):
    req = candidate()
    observed = []

    def scan(received):
        observed.append(received)
        return RawScan(artifact_sha256=DIGEST, request=received, version="1.0", completed=True, output=json.dumps(payload))

    registry = ScannerRegistry({tool: ScanBinding(scan=scan, required=True, timeout_seconds=5)})
    reports = registry.audit(req, {"candidate": DIGEST}, 20)
    result = next(report for report in reports if report.tool == tool)
    assert result.status == "failed" and result.blocks
    assert result.findings[0].rule_id == rule
    assert result.findings[0].path != "../outside"
    assert "redacted-value" not in result.model_dump_json()
    assert observed[0].operation_id == req.operation_id
    assert 0 < observed[0].timeout_seconds <= 5


@pytest.mark.parametrize("raw", [
    RawScan(artifact_sha256=DIGEST, version="1.0", completed=True, output="{}"),
    RawScan(artifact_sha256=DIGEST, version="1.0", completed=True, output='{"errors":["partial"],"results":[]}'),
    RawScan(artifact_sha256=DIGEST, version="1.0", completed=True, output='{"errors":[],"results":[],"results":[]}'),
    RawScan(artifact_sha256="b" * 64, version="1.0", completed=True, output='{"errors":[],"results":[]}'),
])
def test_required_scanner_rejects_incomplete_or_wrong_artifact_results(raw):
    registry = ScannerRegistry({"bandit": ScanBinding(scan=lambda request: raw.model_copy(update={"request": request}), required=True)})
    result = registry.audit(candidate(), {"candidate": DIGEST}, 20)[0]
    assert result.tool == "bandit" and result.status == "not_run" and result.blocks


def test_optional_missing_and_operator_excluded_scanners_are_distinct():
    registry = ScannerRegistry({"bandit": ScanBinding(applicable=False)})
    reports = registry.audit(candidate(), {"candidate": DIGEST}, 20)
    assert reports[0].status == "not_applicable"
    assert all(result.status == "not_run" and not result.blocks for result in reports[1:])

def test_scanner_cannot_replay_report_for_same_bytes_in_another_operation():
    def stale(request):
        previous = request.model_copy(update={"operation_id": uuid4()})
        return RawScan(
            artifact_sha256=DIGEST, request=previous, completed=True, version="1.0",
            output='{"errors":[],"results":[]}',
        )

    registry = ScannerRegistry({"bandit": ScanBinding(scan=stale, required=True)})
    result = registry.audit(candidate(), {"candidate": DIGEST}, 20)[0]
    assert result.status == "not_run" and result.blocks
