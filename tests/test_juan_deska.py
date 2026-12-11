import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest

from timba.contracts import (
    AgentResult, AgentRole, ProjectState, Stage, ValidationResult, operation_id_for,
)


def test_deska_bridge_exports_only_public_state():
    from timba.runtime.deska import DeskaRequest, export_snapshot
    from timba.runtime.models import Usage

    request = DeskaRequest(request_id=uuid4(), brief="Panel público", public=True)
    now = datetime.now(timezone.utc)
    project_id = uuid4()
    state = ProjectState(
        id=project_id, brief="privado", stage=Stage.COMPLETED, revision=3,
        created_at=now, updated_at=now, accepted_artifacts=["ref-1"],
        results={
            AgentRole.BUILDER: AgentResult(
                operation_id=operation_id_for(project_id, Stage.BUILDING, 0),
                role=AgentRole.BUILDER, ok=True, artifact_refs=["ref-1"],
            ),
            AgentRole.VALIDATOR: AgentResult(
                operation_id=operation_id_for(project_id, Stage.VALIDATING, 0),
                role=AgentRole.VALIDATOR, ok=True, validation=ValidationResult(passed=True),
            ),
        },
    )
    with pytest.raises(ValueError):
        export_snapshot(request, state)
    snapshot = export_snapshot(request, state, public_snapshot=True, provider="ollama",
                               model="qwen3:1.7b", usage=Usage(completion_tokens=7))
    assert snapshot.stage == "completed"
    assert snapshot.accepted_artifacts == ("ref-1",)
    assert snapshot.completion_tokens == 7 and snapshot.cost_usd is None
    assert "privado" not in snapshot.model_dump_json()


def test_deska_manifest_and_panel_actions():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node no está instalado")
    result = subprocess.run(
        [node, "--test", "tests/juan_panel.test.mjs"],
        cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=10,
    )
    assert result.returncode == 0, result.stdout + result.stderr
