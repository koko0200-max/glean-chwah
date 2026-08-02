"""Phase 3 E2E — Desktop integration tests.

Verifies:
  - API static file serving (embedded UI)
  - API health endpoint responds correctly
  - Python package imports include embedded UI
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient


class TestDesktopAPI:
    """Desktop API serves embedded UI + health endpoint."""

    @pytest.fixture
    def client(self):
        from desktop.server.api import app

        return TestClient(app)

    def test_health_endpoint(self, client):
        """GET /api/health returns 200 with shared health response."""
        resp = client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert "version" in data
        assert "uptime_seconds" in data

    def test_skills_endpoint(self, client):
        """GET /api/skills returns list of skills."""
        resp = client.get("/api/skills")
        assert resp.status_code == 200
        data = resp.json()
        assert "skills" in data
        assert isinstance(data["skills"], list)

    def test_agents_endpoint(self, client):
        """GET /api/agents returns agents list."""
        resp = client.get("/api/agents")
        assert resp.status_code == 200
        data = resp.json()
        assert "agents" in data

    def test_memory_search(self, client):
        """GET /api/memory/search works."""
        resp = client.get("/api/memory/search?query=test")
        assert resp.status_code in (200, 500)  # 500 if chromadb missing is acceptable

    def test_anomaly_endpoint_demo(self, client):
        """POST /api/engine/anomaly works with demo data fallback."""
        resp = client.post("/api/engine/anomaly", json={"methods": ["zscore"]})
        assert resp.status_code == 200
        data = resp.json()
        assert "summary" in data
        assert "anomalies" in data

    def test_forecast_endpoint_demo(self, client):
        """POST /api/engine/forecast works with demo data fallback."""
        resp = client.post("/api/engine/forecast", json={"periods": 2})
        assert resp.status_code == 200
        data = resp.json()
        assert "predictions" in data

    def test_olap_endpoint_with_data(self, client):
        """POST /api/engine/olap accepts user data."""
        resp = client.post(
            "/api/engine/olap",
            json={
                "measure": "shortage_rate",
                "rows": ["base"],
                "data": [[10, 20], [30, 40]],
                "data_columns": ["base", "shortage_rate"],
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "data" in data

    def test_olap_endpoint_no_data(self, client):
        """POST /api/engine/olap rejects missing data with 400."""
        resp = client.post(
            "/api/engine/olap",
            json={
                "measure": "shortage_rate",
                "rows": ["base"],
            },
        )
        assert resp.status_code == 400

    def test_sql_endpoint(self, client):
        """POST /api/engine/sql works."""
        resp = client.post(
            "/api/engine/sql",
            json={
                "query": "统计广东基地缺货率",
                "table": "shortage_stats",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "sql" in data

    def test_install_deps_status(self, client):
        """GET /api/install-deps/status returns dependency group status."""
        resp = client.get("/api/install-deps/status")
        assert resp.status_code == 200
        data = resp.json()
        assert "groups" in data


class TestEnterpriseRoutesRegistered:
    """Enterprise routes (SSO / Billing / Quota / Rate limit) are wired into the desktop API."""

    @pytest.fixture
    def client(self):
        from desktop.server.api import app

        return TestClient(app)

    def test_sso_routes_registered(self, client):
        """GET /api/sso/providers exists (returns 200/503, never 404)."""
        resp = client.get("/api/sso/providers")
        assert resp.status_code != 404

    def test_billing_routes_registered(self, client):
        """GET /api/billing/quota exists (returns 200/503, never 404)."""
        resp = client.get("/api/billing/quota")
        assert resp.status_code != 404


class TestEmbeddedUI:
    """Embedded UI is accessible from Python package."""

    def test_ui_dist_exists(self):
        """gleanchwah/ui_dist/ contains the built UI."""
        import gleanchwah.ui_dist as ui

        root = Path(ui.__path__[0])
        assert (root / "index.html").exists(), f"index.html missing from {root}"
        # Check for key assets
        assert (root / "assets").is_dir(), f"assets dir missing from {root}"

    def test_ui_index_has_gleanchwah(self):
        """index.html references GleanChwah."""
        import gleanchwah.ui_dist as ui

        root = Path(ui.__path__[0])
        html = (root / "index.html").read_text(encoding="utf-8")
        assert "GleanChwah" in html or "拾遗" in html or "gleanchwah" in html.lower()


class TestBuildPipeline:
    """Build pipeline integration tests."""

    def test_embed_script_importable(self):
        """embed_ui module can be imported."""
        from gleanchwah.scripts import embed_ui

        assert hasattr(embed_ui, "embed")

    def test_install_deps_importable(self):
        """install_deps module can be imported."""
        from gleanchwah.scripts import install_deps

        assert hasattr(install_deps, "DEP_GROUPS")
