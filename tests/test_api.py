"""Smoke tests for the FastAPI app (portal, feeds, admin auth)."""
from fastapi.testclient import TestClient


def _client(tmp_path, monkeypatch, enabled_providers=""):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("ADMIN_TOKEN", "sekret")
    monkeypatch.setenv("ENABLED_PROVIDERS", enabled_providers)
    from app import config as config_mod

    config_mod.settings = config_mod.Settings()
    from app.main import app

    return TestClient(app)


def test_healthz(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        resp = client.get("/healthz")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


def test_portal_renders(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        resp = client.get("/")
        assert resp.status_code == 200
        assert "In progress" in resp.text
        assert "calendar.ics" in resp.text


def test_calendar_feed(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        resp = client.get("/calendar.ics?origin=korea&genre=k-pop")
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/calendar")
        assert resp.text.startswith("BEGIN:VCALENDAR")
        assert "Korean" in resp.text  # X-WR-CALNAME reflects the filter


def test_admin_refresh_requires_token(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        assert client.post("/admin/refresh").status_code == 403


def test_admin_refresh_runs(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        resp = client.post(
            "/admin/refresh", headers={"X-Admin-Token": "sekret"}
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["new"] == 0
        assert body["stats"]["total"] == 0
