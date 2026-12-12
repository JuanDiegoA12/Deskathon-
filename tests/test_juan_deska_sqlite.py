import json
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import pytest

from timba.contracts import (
    AgentResult, AgentRole, Stage, ValidationResult, operation_id_for,
)
from timba.storage import ProjectConflict, ProjectNotFound, SQLiteStore


def request_file(tmp_path, *, request_id=None, brief="Conciliar datos sintéticos", public=True):
    request_id = request_id or uuid4()
    path = tmp_path / f"{request_id}.json"
    path.write_text(json.dumps({"request_id": str(request_id), "brief": brief, "public": public}))
    return path, request_id


def test_import_is_atomic_idempotent_and_survives_a_reopen(tmp_path):
    from timba.runtime.deska import SQLiteDeskaIntake, submit_request

    db = tmp_path / "timba.sqlite3"
    path, request_id = request_file(tmp_path)
    opened = SQLiteStore(db)
    # An old project with the same text cannot be associated implicitly.
    old = opened.create("Conciliar datos sintéticos")

    def import_once(_):
        return submit_request(path, SQLiteDeskaIntake(SQLiteStore(db)))

    with ThreadPoolExecutor(max_workers=4) as workers:
        a, b, c, d = workers.map(import_once, range(4))
    assert a == b == c == d
    assert a.id != old.id and a.stage == Stage.QUEUED
    reopened = SQLiteStore(db)
    assert reopened.get_execution(a.id) is None
    assert [event.kind for event in reopened.events(a.id)] == ["project_created"]
    assert SQLiteDeskaIntake(reopened).get(request_id) == reopened.get(a.id)
    assert {state.id for state in reopened.list_projects()} == {a.id, old.id}


def test_failed_event_insertion_leaves_no_project_or_link(tmp_path, monkeypatch):
    from timba.runtime.deska import SQLiteDeskaIntake, read_request

    path, request_id = request_file(tmp_path)
    store = SQLiteStore(tmp_path / "timba.sqlite3")
    intake = SQLiteDeskaIntake(store)
    request = read_request(path)

    def fail(*args):
        raise ValueError("simulated transition write failure")

    with monkeypatch.context() as patch:
        patch.setattr(store, "_append", fail)
        with pytest.raises(ValueError, match="transition write failure"):
            intake(request)
    assert not store.list_projects()
    with pytest.raises(ProjectNotFound):
        intake.get(request_id)
    assert intake(request).stage == Stage.QUEUED


def test_explicit_association_requires_same_brief_and_cannot_be_reassigned(tmp_path):
    from timba.runtime.deska import SQLiteDeskaIntake, read_request

    store = SQLiteStore(tmp_path / "timba.sqlite3")
    original = store.create("Conciliar datos sintéticos")
    other = store.create(original.brief)
    wrong = store.create("Otro contenido")
    intake = SQLiteDeskaIntake(store)
    path, request_id = request_file(tmp_path)
    request = read_request(path)
    with pytest.raises(ProjectConflict):
        intake(request, project_id=wrong.id)
    with pytest.raises(ProjectNotFound):
        intake(request, project_id=uuid4())
    assert intake(request, project_id=original.id) == original
    assert intake(request) == original
    with pytest.raises(ProjectConflict):
        intake(request, project_id=other.id)
    with pytest.raises(ProjectConflict):
        intake(read_request(request_file(tmp_path)[0]), project_id=original.id)
    changed = read_request(request_file(tmp_path, request_id=request_id, brief="Texto distinto")[0])
    with pytest.raises(ProjectConflict):
        intake(changed)
    assert intake.get(request_id) == original
    assert len(store.list_projects()) == 3


def test_real_cli_reads_a_complete_snapshot_directly_from_sqlite(tmp_path, capsys):
    from timba.cli import main as core_cli
    from timba.runtime.deska import main
    from timba.runtime.deska import DeskaSnapshot, SQLiteDeskaIntake

    db = tmp_path / "timba.sqlite3"
    args = ["--db", str(db)]
    path, request_id = request_file(tmp_path)
    assert main([*args, "import-request", str(path)]) == 0
    imported = json.loads(capsys.readouterr().out)
    assert imported["request_id"] == str(request_id)
    assert imported["stage"] == "queued"
    store = SQLiteStore(db)
    original = SQLiteDeskaIntake(store).get(request_id)
    assert str(original.id) == imported["project_id"]
    active = store.transition(original, Stage.ANALYZING, "stage_started", data={"text": "dato reservado"})
    builder = AgentResult(
        operation_id=operation_id_for(original.id, Stage.BUILDING, 0),
        role=AgentRole.BUILDER, ok=True, artifact_refs=["ref-real", "ghp_" + "x" * 24],
        outputs={"private": "resultado reservado"},
    )
    validator = AgentResult(
        operation_id=operation_id_for(original.id, Stage.VALIDATING, 0),
        role=AgentRole.VALIDATOR, ok=True, validation=ValidationResult(passed=True, checks=["ruta privada"]),
    )
    complete = store.transition(
        active, Stage.COMPLETED, "project_completed",
        data={"private": "valor reservado"},
        changes={"results": {AgentRole.BUILDER: builder, AgentRole.VALIDATOR: validator},
                 "accepted_artifacts": builder.artifact_refs},
    )
    assert core_cli([*args, "show", str(original.id)]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert "execution_requested" in summary and "results" not in summary

    assert main([*args, "show-project", str(request_id)]) == 0
    assert json.loads(capsys.readouterr().out)["revision"] == complete.revision
    assert main([*args, "export-status", str(request_id), "--public-snapshot"]) == 0
    output = capsys.readouterr().out
    snapshot = DeskaSnapshot.model_validate_json(output)
    assert snapshot.project_id == complete.id and snapshot.stage == "completed"
    assert snapshot.accepted_artifacts == ("ref-real",)
    assert snapshot.checks == ("Validación aprobada.",)
    assert [event.kind for event in snapshot.events] == ["project_created", "project_completed"]
    assert all(text not in output for text in ("reservado", "ruta privada", "ghp_", "execution_requested"))
    assert SQLiteDeskaIntake(SQLiteStore(db)).get(request_id) == complete
    node = shutil.which("node")
    if node:
        script = """
        import assert from 'node:assert/strict';
        import { readFileSync } from 'node:fs';
        import { createActions } from './deska/community-panel/actions.mjs';
        const snapshot = JSON.parse(readFileSync(0, 'utf8'));
        const request_id = snapshot.request_id;
        const records = new Map();
        const actions = createActions({
          keys: async () => [...records.keys()],
          get: async (key) => records.get(key),
          set: async (key, value) => records.set(key, value),
        });
        assert.equal((await actions.run('register_request', { request_id, brief: 'Demo', public: true })).ok, true);
        assert.equal((await actions.run('read_request', { request_id })).found, true);
        await actions.importSnapshot(snapshot);
        assert.deepEqual((await actions.run('read_status', { request_id })).accepted_artifacts, ['ref-real']);
        assert.deepEqual((await actions.run('list_apps', {})).apps, [
          { project_id: snapshot.project_id, artifact_ref: 'ref-real' },
        ]);
        """
        result = subprocess.run(
            [node, "--input-type=module", "-e", script], input=output, text=True,
            cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=10,
        )
        assert result.returncode == 0, result.stderr


def test_analysis_stage_is_visible_locally_and_fails_closed_in_panel_projection(tmp_path, capsys):
    from timba.runtime.deska import SQLiteDeskaIntake, main, submit_request

    db = tmp_path / "timba.sqlite3"
    path, request_id = request_file(tmp_path)
    store = SQLiteStore(db)
    project = submit_request(path, SQLiteDeskaIntake(store))
    state = store.transition(project, Stage.ANALYZING, "stage_started")
    args = ["--db", str(db)]
    assert main([*args, "show-project", str(request_id)]) == 0
    assert json.loads(capsys.readouterr().out)["stage"] == "analyzing"
    assert main([*args, "export-status", str(request_id), "--public-snapshot"]) == 2
    error = capsys.readouterr()
    assert not error.out and "analyzing" in error.err

    error_state = store.cancel(state.id)
    assert main([*args, "export-status", str(request_id), "--public-snapshot"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["error_code"] == "cancelled"
    assert output["stage"] == "cancelled"
    assert [e["sequence"] for e in output["events"]] == [0, error_state.revision]


@pytest.mark.parametrize("brief,public", [
    ("Conciliar datos de prueba", False),
    ("Conciliar datos de prueba", 1),
    ("password=supersecreto", True),
])
def test_import_rejects_private_or_credential_bearing_request(tmp_path, capsys, brief, public):
    from timba.runtime.deska import main

    db = tmp_path / "timba.sqlite3"
    path, _ = request_file(tmp_path, brief=brief, public=public)
    assert main(["--db", str(db), "import-request", str(path)]) == 2
    output = capsys.readouterr()
    assert not output.out and brief not in output.err
    assert not SQLiteStore(db).list_projects()


def test_snapshot_rejects_projects_reserved_with_private_resources(tmp_path, capsys):
    from timba.runtime.deska import SQLiteDeskaIntake, main, submit_request

    db = tmp_path / "timba.sqlite3"
    store = SQLiteStore(db)
    path, request_id = request_file(tmp_path)
    project = submit_request(path, SQLiteDeskaIntake(store))
    store.reserve_execution(project.id, {"resource_ids": ["private_csv"]})
    assert main(["--db", str(db), "export-status", str(request_id), "--public-snapshot"]) == 2
    output = capsys.readouterr()
    assert not output.out and "private_csv" not in output.err
