import pytest
from fastapi.testclient import TestClient

from timba.api import create_default_app


@pytest.mark.parametrize(
    ("factory", "reason", "action"),
    [
        (None, "runtime_unconfigured", "TIMBA_RUNTIME_FACTORY"),
        ("m07_failing_plugin:create", "runtime_load_failed", "configuración"),
        ("timba.m05_runtime:create_runtime", "deployment_missing", "TIMBA_M05_DEPLOYMENT"),
    ],
)
def test_runtime_unavailability_explains_safe_next_step(tmp_path, monkeypatch, factory, reason, action):
    monkeypatch.setenv("TIMBA_DB", str(tmp_path / "projects.sqlite3"))
    token = "fixture_" * 5
    monkeypatch.setenv("TIMBA_API_TOKEN", token)
    monkeypatch.delenv("TIMBA_M05_DEPLOYMENT", raising=False)
    internal_detail = "detalle privado del plugin de prueba"
    if factory is None:
        monkeypatch.delenv("TIMBA_RUNTIME_FACTORY", raising=False)
    else:
        monkeypatch.setenv("TIMBA_RUNTIME_FACTORY", factory)
    (tmp_path / "m07_failing_plugin.py").write_text(
        f"def create():\n    raise RuntimeError({internal_detail!r})\n", encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))

    client = TestClient(
        create_default_app(), base_url="http://127.0.0.1:8000", client=("127.0.0.1", 50000),
        headers={"Authorization": f"Bearer {token}"},
    )
    saved = client.post("/projects", json={"brief": "Conciliación", "defer_start": True})
    assert saved.status_code == 201
    project_id = saved.json()["id"]
    report = client.get("/runtime", params={"project_id": project_id})
    assert report.status_code == 200
    assert report.json()["available"] is False
    assert report.json().get("reason") == reason
    assert action in report.json()["message"]
    start = client.post(f"/projects/{project_id}/start", json={"public_search_topics": ["conciliación"]})
    assert start.status_code == 503
    assert action in start.json()["detail"]
    assert internal_detail not in report.text + start.text
    assert client.get(f"/projects/{project_id}/execution").json() is None
