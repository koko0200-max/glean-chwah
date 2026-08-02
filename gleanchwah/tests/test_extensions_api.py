"""Integration tests for the extended feature API routers."""

import uuid

import pytest
from desktop.server.api import app
from fastapi.testclient import TestClient

from gleanchwah.community import service

client = TestClient(app)


@pytest.fixture(autouse=True)
def _isolated_registry(tmp_path, monkeypatch):
    """Point the registry service at a temp file so tests never pollute the
    bundled ``community/registry.json``."""
    monkeypatch.setattr(service, "_REGISTRY_PATH", tmp_path / "registry.json")
    yield


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert "version" in data
    assert "uptime_seconds" in data


def test_registry_list_and_submit():
    r = client.get("/api/registry/skills")
    assert r.status_code == 200
    r = client.post(
        "/api/registry/submit",
        json={
            "name": f"ci_test_{uuid.uuid4().hex[:8]}",
            "version": "0.1.0",
            "description": "x",
            "source_url": "file://y",
        },
    )
    assert r.status_code == 200
    assert r.json()["ok"] is True


def test_hub_stats():
    r = client.get("/api/hub/stats")
    assert r.status_code == 200
    assert r.json()["total"] > 0


def test_workflows_list():
    r = client.get("/api/workflows")
    assert r.status_code == 200
    assert len(r.json()["workflows"]) >= 1


def test_observability_status():
    r = client.get("/api/observability/status")
    assert r.status_code == 200
    assert "status" in r.json()


def test_dashboard_metrics():
    r = client.get("/api/dashboard/metrics")
    assert r.status_code == 200
    body = r.json()
    assert "status" in body


def test_metrics_endpoint():
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "http_requests_total" in r.text
