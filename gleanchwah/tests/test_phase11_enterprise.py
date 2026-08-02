"""Phase 11 E2E — Enterprise features.

Covers:
  - 11.1 SSO/OAuth2: register / authorize_url / callback
  - 11.2 Audit export: CSV / Markdown filters
  - 11.3 Billing: record / quota / check / summary
  - 11.4 Backup: export_all / save_to_file / cleanup
  - 11.5 Webhooks: register / notify / delivery log
"""

from __future__ import annotations

import shutil
import sqlite3
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import pytest

# ══════════════════════════════════════════════════════════════════════
# 11.1 — SSO
# ══════════════════════════════════════════════════════════════════════


class TestSSO:
    @pytest.fixture
    def sso(self):
        from gleanchwah.enterprise.sso import SSOManager

        return SSOManager(default_org_id=1)

    def test_register_providers(self, sso):
        sso.register("wecom", "cid", "secret", "http://localhost/cb")
        sso.register("google", "gid", "gsecret")
        assert set(sso.registered_providers) == {"wecom", "google"}

    def test_register_unknown(self, sso):
        with pytest.raises(ValueError, match="Unknown provider"):
            sso.register("unknown", "a", "b")

    def test_authorize_url(self, sso):
        sso.register("google", "cid", "secret", "http://localhost/cb")
        url = sso.authorize_url("google")
        assert "accounts.google.com" in url
        assert "client_id=cid" in url
        assert "state=" in url

    def test_authorize_unregistered(self, sso):
        with pytest.raises(ValueError, match="not registered"):
            sso.authorize_url("wecom")

    @pytest.mark.asyncio
    async def test_callback(self, sso, monkeypatch):
        from gleanchwah.enterprise.sso import enable_sso_mock

        monkeypatch.setenv("GLEANCHWAH_SSO_MOCK", "1")
        enable_sso_mock()
        sso.register("google", "cid", "secret", "http://localhost/cb")
        info = await sso.callback("google", code="mock_code")
        assert info["provider"] == "google"
        assert "sub" in info
        assert "name" in info

    @pytest.mark.asyncio
    async def test_callback_bad_state(self, sso):
        sso.register("google", "cid", "secret")
        with pytest.raises(ValueError, match="Invalid or expired state"):
            await sso.callback("google", code="x", state="bogus_state")


# ══════════════════════════════════════════════════════════════════════
# 11.2 — Audit Export
# ══════════════════════════════════════════════════════════════════════


class TestAuditExport:
    @pytest.fixture
    def exporter(self):
        from gleanchwah.enterprise.audit_export import AuditExporter

        d = tempfile.mkdtemp()
        exp = AuditExporter(db_path=Path(d) / "audit.db")
        # Seed some data

        conn = sqlite3.connect(str(Path(d) / "audit.db"))
        conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT, method TEXT, path TEXT,
                status INTEGER, username TEXT, duration_ms INTEGER
            )
        """)
        for i in range(5):
            conn.execute(
                "INSERT INTO audit_log (timestamp, method, path, status, username, duration_ms) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    f"2026-07-{20 + i:02d}T10:00:00",
                    "GET",
                    f"/api/v1/test/{i}",
                    200,
                    "admin",
                    10 + i,
                ),
            )
        conn.commit()
        conn.close()
        yield exp
        shutil.rmtree(d, ignore_errors=True)

    def test_csv_export(self, exporter):
        csv_text = exporter.to_csv()
        assert "timestamp" in csv_text
        assert "GET" in csv_text
        assert "admin" in csv_text

    def test_csv_filtered(self, exporter):
        csv_text = exporter.to_csv(user="admin", method="GET")
        assert "admin" in csv_text

    def test_markdown_export(self, exporter):
        md = exporter.to_markdown()
        assert "# 审计报告" in md
        assert "admin" in md

    def test_pdf_export(self, exporter):
        pdf = exporter.to_pdf()
        assert pdf is not None
        assert isinstance(pdf, bytes)
        assert len(pdf) > 0


# ══════════════════════════════════════════════════════════════════════
# 11.3 — Billing
# ══════════════════════════════════════════════════════════════════════


class TestBilling:
    @pytest.fixture
    def bm(self):
        from gleanchwah.enterprise.billing import BillingManager

        d = tempfile.mkdtemp()
        m = BillingManager(db_path=Path(d) / "billing.db", default_quota=10000)
        yield m
        m.close()
        shutil.rmtree(d, ignore_errors=True)

    def test_record_and_quota(self, bm):
        bm.record(
            user_id=1,
            org_id=1,
            provider="deepseek",
            model="deepseek-chat",
            prompt_tokens=500,
            completion_tokens=300,
        )
        bm.record(
            user_id=1,
            org_id=1,
            provider="deepseek",
            model="deepseek-chat",
            prompt_tokens=200,
            completion_tokens=100,
        )

        quota = bm.get_quota(org_id=1)
        assert quota["used"] == 1100
        assert quota["limit"] == 10000
        assert quota["remaining"] == 8900

    def test_check_quota(self, bm):
        assert bm.check_quota(org_id=1, tokens_needed=5000) is True
        bm.record(
            user_id=1, org_id=1, provider="d", model="m", prompt_tokens=9500, completion_tokens=0
        )
        assert bm.check_quota(org_id=1, tokens_needed=1000) is False

    def test_set_custom_quota(self, bm):
        bm.set_quota(org_id=1, monthly_limit=5000)
        quota = bm.get_quota(1)
        assert quota["limit"] == 5000

    def test_org_summary(self, bm):
        bm.record(1, 1, "d", "m", 400, 100)
        summary = bm.org_summary(1)
        assert summary["total_tokens"] == 500
        assert summary["total_calls"] == 1

    def test_top_users(self, bm):
        bm.record(10, 1, "d", "m", 1000, 0)
        bm.record(20, 1, "d", "m", 500, 0)
        bm.record(20, 1, "d", "m", 500, 0)
        top = bm.top_users(1)
        assert top[0]["user_id"] == 20  # 1000 tokens

    def test_monthly_summary(self, bm):
        bm.record(1, 1, "d", "m", 100, 50)
        now = datetime.now(UTC)
        summary = bm.monthly_summary(1, now.year, now.month)
        assert len(summary) >= 1


# ══════════════════════════════════════════════════════════════════════
# 11.4 — Backup
# ══════════════════════════════════════════════════════════════════════


class TestBackup:
    @pytest.fixture
    def backup(self):
        from gleanchwah.enterprise.backup import DataBackup
        from gleanchwah.multi_tenant.shared_memory import SharedMemory
        from gleanchwah.multi_tenant.users import UserManager

        d = tempfile.mkdtemp()
        dp = Path(d)

        um = UserManager(db_path=dp / "u.db")
        um.register("a@t.com", "pass1234", "Alice", org_id=1)

        sm = SharedMemory(org_id=1, base_dir=str(dp))
        sm.write("test memory", 10, "Alice")

        bk = DataBackup(org_id=1, backup_dir=str(dp / "backups"), users=um, shared_memory=sm)
        yield bk
        um.close()
        sm.close()
        shutil.rmtree(d, ignore_errors=True)

    def test_export_all(self, backup):
        data = backup.export_all()
        assert data["org_id"] == 1
        assert "exported_at" in data
        assert len(data["users"]) == 1
        assert len(data["shared_memory"]) >= 1

    def test_save_to_file(self, backup):
        path = backup.save_to_file("test_backup.json.gz")
        assert path.exists()
        assert path.stat().st_size > 0

    def test_save_to_json(self, backup):
        path = backup.save_to_json("test_backup.json")
        assert path.exists()
        import json

        data = json.loads(path.read_text())
        assert data["org_id"] == 1

    def test_cleanup(self, backup):
        for i in range(15):
            backup.save_to_json(f"org_1_backup_{i}.json")
        deleted = backup.cleanup(keep=5)
        assert deleted == 10


# ══════════════════════════════════════════════════════════════════════
# 11.5 — Webhooks
# ══════════════════════════════════════════════════════════════════════


class TestWebhooks:
    @pytest.fixture
    def wh(self, monkeypatch):
        from gleanchwah.enterprise.webhooks import WebhookManager

        d = tempfile.mkdtemp()
        m = WebhookManager(org_id=1, db_path=Path(d) / "wh.db")

        # Mock httpx.AsyncClient so webhook delivery doesn't make real HTTP requests
        class _MockResponse:
            status_code = 200
            text = "OK"

        class _MockAsyncClient:
            def __init__(self, *args, **kwargs):
                self.calls = []

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def post(self, *args, **kwargs):
                return _MockResponse()

        import httpx as _httpx_mod

        monkeypatch.setattr(_httpx_mod, "AsyncClient", _MockAsyncClient)

        yield m
        m.close()
        shutil.rmtree(d, ignore_errors=True)

    def test_register_and_list(self, wh):
        wh.register(
            "https://qyapi.weixin.qq.com/webhook?key=xyz",
            events=["anomaly.detected", "quota.warning"],
            description="企业微信告警",
        )
        hooks = wh.list_all()
        assert len(hooks) == 1
        assert hooks[0]["url"] == "https://qyapi.weixin.qq.com/webhook?key=xyz"
        assert "anomaly.detected" in hooks[0]["events"]

    def test_register_multiple(self, wh):
        wh.register("url1", ["a"], "d1")
        wh.register("url2", ["b", "c"], "d2")
        assert len(wh.list_all()) == 2

    @pytest.mark.asyncio
    async def test_notify(self, wh):
        wh.register("https://mock.example/webhook", events=["anomaly.detected"])
        sent = await wh.notify("anomaly.detected", {"base": "广东", "rate": 32.5})
        assert sent == 1

        # Unsubscribed event — no delivery
        sent2 = await wh.notify("other.event", {})
        assert sent2 == 0

    @pytest.mark.asyncio
    async def test_wildcard_subscription(self, wh):
        wh.register("https://mock.example/webhook", events=["*"])
        sent = await wh.notify("anything", {})
        assert sent == 1

    def test_toggle(self, wh):
        wid = wh.register("url", ["e"])
        wh.toggle(wid, enabled=False)
        hooks = wh.list_all()
        assert hooks[0]["enabled"] == 0

    def test_delete(self, wh):
        wid = wh.register("url", ["e"])
        assert wh.delete(wid) is True
        assert len(wh.list_all()) == 0

    @pytest.mark.asyncio
    async def test_recent_deliveries(self, wh):
        wh.register("https://mock.example/webhook", events=["test"])
        await wh.notify("test", {"x": 1})
        deliveries = wh.recent_deliveries()
        assert len(deliveries) == 1
        assert deliveries[0]["event"] == "test"
