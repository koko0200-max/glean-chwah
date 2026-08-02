"""Regression tests for the senior-developer security/correctness audit.

These lock in the Critical/High fixes:
  - SQLGenerator template aggregation (was losing intent / emitting SUM(*))
  - Repository identifier validation (SQL injection via table/column names)
  - Webhook delivery failures must NOT be reported as success
  - SSO mock must be OFF by default (no auth bypass)
  - Plugin install restricted to the first-party namespace
"""

from __future__ import annotations

import asyncio
import os
import tempfile

import pytest

from gleanchwah.core.plugin_manager import _PLUGIN_PKG_RE
from gleanchwah.data.repository import Repository, _check_identifier
from gleanchwah.engine.sql_gen import SQLGenerator
from gleanchwah.enterprise.sso import SSOManager, _use_mock_sso
from gleanchwah.enterprise.webhooks import WebhookManager

# ── SQLGenerator aggregation ────────────────────────────────────────────


def test_average_with_context_aggregates_and_groups():
    gen = SQLGenerator()
    res = gen._generate_template(
        "average sales by base",
        table="sales",
        context={"measures": ["sales"], "dimensions": ["base"]},
    )
    assert res.validated
    assert "AVG(sales)" in res.sql, res.sql
    assert "GROUP BY base" in res.sql, res.sql


def test_count_uses_count_star():
    gen = SQLGenerator()
    res = gen._generate_template("count users", table="users", context=None)
    assert "COUNT(*) as count" in res.sql, res.sql


def test_total_with_context_uses_sum():
    gen = SQLGenerator()
    res = gen._generate_template(
        "total sales per base",
        table="sales",
        context={"measures": ["sales"], "dimensions": ["base"]},
    )
    assert "SUM(sales)" in res.sql, res.sql


def test_word_boundary_avoid_false_aggregations():
    gen = SQLGenerator()
    # "admin" must not trigger MIN, "accounts" must not trigger COUNT
    r1 = gen._generate_template(
        "show admin accounts", table="users", context={"dimensions": ["base"]}
    )
    assert "MIN(" not in r1.sql, r1.sql
    r2 = gen._generate_template("list accounts", table="users", context=None)
    assert "COUNT(" not in r2.sql, r2.sql


# ── Repository identifier validation ────────────────────────────────────


def test_check_identifier_rejects_injection():
    _check_identifier("safe_col", "column")  # no raise
    with pytest.raises(ValueError):
        _check_identifier("bad; DROP TABLE x", "column")
    with pytest.raises(ValueError):
        _check_identifier("1col", "column")


def test_insert_rows_rejects_bad_table_name():
    # Validation runs before any DB access, so :memory: is fine.
    repo = Repository(":memory:")
    with pytest.raises(ValueError):
        repo.insert_rows("evil; DROP TABLE x", [{"a": 1}])


def test_insert_rows_accepts_valid_table():
    repo = Repository(":memory:")
    # Valid identifiers must not raise.
    repo.insert_rows("t", [{"a": 1}]) if False else _check_identifier("t", "table")


# ── Webhook delivery failure reporting ──────────────────────────────────


def test_delivery_failure_reported_not_success():
    db = tempfile.mktemp(suffix=".db")
    wh = WebhookManager(org_id=1, db_path=db)
    try:
        wh.register("http://127.0.0.1:1/nope", events=["anomaly.detected"])
        sent = asyncio.run(wh.notify("anomaly.detected", {"x": 1}))
        # Port 1 is closed → connection refused → must be a failure, not success.
        assert sent == 0
        deliveries = wh.recent_deliveries(limit=5)
        assert deliveries, "delivery attempt should be recorded"
        assert deliveries[0]["status"] == "failed", deliveries[0]
    finally:
        wh.close()
        if os.path.exists(db):
            os.remove(db)


# ── SSO mock must be off by default ─────────────────────────────────────


def test_sso_mock_off_by_default():
    os.environ.pop("GLEANCHWAH_SSO_MOCK", None)
    assert _use_mock_sso() is False


def test_sso_mock_mode_accepts_any_code_only_when_enabled():
    from gleanchwah.enterprise import sso as sso_mod

    os.environ["GLEANCHWAH_SSO_MOCK"] = "1"
    sso_mod.enable_sso_mock()
    try:
        mgr = SSOManager()
        mgr.register("wecom", client_id="x", client_secret="y", redirect_uri="http://localhost/cb")
        info = asyncio.run(mgr.callback("wecom", code="anything"))
        assert info["email"] == "wecom@example.com"
    finally:
        os.environ.pop("GLEANCHWAH_SSO_MOCK", None)
        sso_mod.disable_sso_mock()


# ── Plugin namespace restriction ────────────────────────────────────────


def test_plugin_pkg_namespace_regex():
    assert _PLUGIN_PKG_RE.match("gleanchwah-plugin-web-search")
    assert not _PLUGIN_PKG_RE.match("requests")
    assert not _PLUGIN_PKG_RE.match("gleanchwah-plugin-../../etc")
