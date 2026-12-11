import os
import stat
from uuid import uuid4

import pytest

from timba.contracts import Stage
from timba.storage import ProjectConflict, ProjectNotFound, SQLiteStore


def test_storage_creates_private_database_and_locks_with_public_umask(tmp_path):
    path = tmp_path / "projects.sqlite3"
    previous_umask = os.umask(0o022)
    try:
        store = SQLiteStore(path)
        project = store.create("Requisito privado")
        with store.execution(project.id) as acquired:
            assert acquired
            assert stat.S_IMODE(store.lock_dir.stat().st_mode) == 0o700
            lock = store.lock_dir / f"{project.id}.lock"
            assert stat.S_IMODE(lock.stat().st_mode) == 0o600
    finally:
        os.umask(previous_umask)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_storage_restricts_existing_database_and_locks_without_losing_projects(tmp_path):
    path = tmp_path / "projects.sqlite3"
    store = SQLiteStore(path)
    project = store.create("Mantener requisito")
    with store.execution(project.id):
        pass
    lock = store.lock_dir / f"{project.id}.lock"
    path.chmod(0o644)
    store.lock_dir.chmod(0o755)
    lock.chmod(0o644)

    reopened = SQLiteStore(path)
    assert reopened.get(project.id) == project
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    with reopened.execution(project.id) as acquired:
        assert acquired
        assert stat.S_IMODE(reopened.lock_dir.stat().st_mode) == 0o700
        assert stat.S_IMODE(lock.stat().st_mode) == 0o600


def test_create_and_events_survive_reopening(tmp_path):
    path = tmp_path / "projects.sqlite3"
    store = SQLiteStore(path)
    original = store.create("Revisar un requisito")
    active = store.transition(original, Stage.RESEARCHING, "stage_started")
    recovered = SQLiteStore(path)
    assert recovered.get(original.id) == active
    assert [(e.sequence, e.stage) for e in recovered.events(original.id)] == [
        (0, Stage.QUEUED), (1, Stage.RESEARCHING)
    ]
    assert [e.sequence for e in recovered.events(original.id, after=0, limit=1)] == [1]


def test_cancel_fences_stale_writes_and_is_idempotent(tmp_path):
    store = SQLiteStore(tmp_path / "projects.sqlite3")
    original = store.create("Revisar un requisito")
    cancelled = store.cancel(original.id)
    with pytest.raises(ProjectConflict):
        store.transition(original, Stage.RESEARCHING, "stage_started")
    assert store.cancel(original.id) == cancelled
    assert [event.kind for event in store.events(original.id)] == ["project_created", "project_cancelled"]


def test_unknown_projects_are_distinct_from_empty_event_streams(tmp_path):
    store = SQLiteStore(tmp_path / "projects.sqlite3")
    for operation in (store.get, store.events, store.cancel):
        with pytest.raises(ProjectNotFound):
            operation(uuid4())


def test_failed_event_write_rolls_back_the_snapshot(tmp_path):
    store = SQLiteStore(tmp_path / "projects.sqlite3")
    original = store.create("Comprobar atomicidad")
    with pytest.raises(ValueError):
        store.transition(original, Stage.RESEARCHING, "stage_started", data={"bad": float("nan")})
    assert store.get(original.id) == original
    assert [event.sequence for event in store.events(original.id)] == [0]


def test_store_initialization_waits_for_existing_writer(tmp_path):
    import sqlite3
    from concurrent.futures import ThreadPoolExecutor, TimeoutError
    from contextlib import closing
    from threading import Event

    path = tmp_path / "projects.sqlite3"
    attempting = Event()

    def initialize():
        attempting.set()
        return SQLiteStore(path)

    with closing(sqlite3.connect(path)) as existing, ThreadPoolExecutor(max_workers=1) as pool:
        existing.execute("BEGIN IMMEDIATE")
        future = pool.submit(initialize)
        try:
            assert attempting.wait(timeout=2)
            with pytest.raises(TimeoutError):
                future.result(timeout=0.15)
        finally:
            existing.rollback()
        store = future.result(timeout=3)
    assert store.create("Inicialización concurrente").stage == Stage.QUEUED
