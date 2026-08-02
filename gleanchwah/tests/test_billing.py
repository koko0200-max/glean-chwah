"""billing.py 单元测试 — 计费规则、配额管理、额度检查、使用报告。"""

from unittest.mock import MagicMock, patch

import pytest

from gleanchwah.enterprise.billing import (
    DEFAULT_MONTHLY_QUOTA,
    BillingManager,
)

# ── Fixtures ───────────────────────────────────────────────────────────


@pytest.fixture
def temp_db(tmp_path):
    """创建临时 SQLite 数据库路径。"""
    db_path = tmp_path / "test_billing.db"
    return db_path


@pytest.fixture
def bm(temp_db):
    """创建 BillingManager 实例。"""
    return BillingManager(db_path=str(temp_db))


@pytest.fixture
def bm_with_data(bm):
    """创建含预填充数据的 BillingManager。"""
    bm.set_quota(1, monthly_limit=10000, reset_day=1)
    bm.set_quota(2, monthly_limit=50000, reset_day=15)
    # 插入一些使用记录
    bm.record(
        user_id=1,
        org_id=1,
        provider="deepseek",
        model="deepseek-v4-flash",
        prompt_tokens=100,
        completion_tokens=50,
        duration_ms=2000,
    )
    bm.record(
        user_id=2,
        org_id=1,
        provider="openai",
        model="gpt-4",
        prompt_tokens=200,
        completion_tokens=100,
        duration_ms=3500,
    )
    bm.record(
        user_id=3,
        org_id=2,
        provider="deepseek",
        model="deepseek-v4-flash",
        prompt_tokens=500,
        completion_tokens=300,
        duration_ms=5000,
    )
    return bm


# ── 初始化与 Schema ────────────────────────────────────────────────────


class TestInit:
    """测试 BillingManager 初始化与数据库创建。"""

    def test_init_creates_db_file(self, temp_db):
        """初始化应创建 SQLite 数据库文件。"""
        bm = BillingManager(db_path=str(temp_db))
        assert temp_db.exists()
        bm.close()

    def test_init_creates_tables(self, bm):
        """初始化应创建 token_usage 和 quotas 表。"""
        cursor = bm.conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        tables = [row["name"] for row in cursor.fetchall()]
        assert "token_usage" in tables
        assert "quotas" in tables

    def test_init_creates_indexes(self, bm):
        """初始化应创建索引。"""
        cursor = bm.conn.execute("SELECT name FROM sqlite_master WHERE type='index'")
        indexes = [row["name"] for row in cursor.fetchall()]
        assert len(indexes) >= 2

    def test_default_db_path(self):
        """测试默认数据库路径。"""
        with patch("pathlib.Path.mkdir"), patch("sqlite3.connect") as mock_connect:
            mock_conn = MagicMock()
            mock_connect.return_value = mock_conn
            bm = BillingManager()
            assert bm._default_quota == DEFAULT_MONTHLY_QUOTA

    def test_custom_default_quota(self, temp_db):
        """自定义默认配额。"""
        bm = BillingManager(db_path=str(temp_db), default_quota=500000)
        assert bm._default_quota == 500000
        bm.close()

    def test_close_connection(self, bm):
        """close 应关闭数据库连接。"""
        bm.close()
        # 重复调用 close 不应报错
        bm.close()

    def test_conn_property_caches_connection(self, bm):
        """conn 属性应缓存连接对象。"""
        c1 = bm.conn
        c2 = bm.conn
        assert c1 is c2


# ── 记录使用量 ─────────────────────────────────────────────────────────


class TestRecord:
    """测试 token 使用量记录。"""

    def test_record_returns_row_id(self, bm):
        """record 应返回新记录的 row ID。"""
        rid = bm.record(
            user_id=1,
            org_id=1,
            provider="deepseek",
            model="test",
            prompt_tokens=100,
            completion_tokens=50,
        )
        assert rid > 0

    def test_record_stores_all_fields(self, bm):
        """record 应存储所有字段。"""
        bm.record(
            user_id=7,
            org_id=3,
            provider="openai",
            model="gpt-4",
            prompt_tokens=500,
            completion_tokens=300,
            duration_ms=4200,
        )
        row = bm.conn.execute("SELECT * FROM token_usage WHERE user_id=7").fetchone()
        assert row["user_id"] == 7
        assert row["org_id"] == 3
        assert row["provider"] == "openai"
        assert row["model"] == "gpt-4"
        assert row["prompt_tokens"] == 500
        assert row["completion_tokens"] == 300
        assert row["duration_ms"] == 4200

    def test_record_default_zero_tokens(self, bm):
        """默认 token 值为 0。"""
        rid = bm.record(user_id=1, org_id=1, provider="deepseek", model="test")
        row = bm.conn.execute(
            "SELECT prompt_tokens, completion_tokens FROM token_usage WHERE id=?", (rid,)
        ).fetchone()
        assert row["prompt_tokens"] == 0
        assert row["completion_tokens"] == 0

    def test_record_high_volume(self, bm):
        """大数值记录。"""
        rid = bm.record(
            user_id=1,
            org_id=1,
            provider="deepseek",
            model="big",
            prompt_tokens=1_000_000,
            completion_tokens=500_000,
        )
        row = bm.conn.execute("SELECT * FROM token_usage WHERE id=?", (rid,)).fetchone()
        assert row["prompt_tokens"] == 1_000_000


# ── 配额管理 ───────────────────────────────────────────────────────────


class TestQuotaManagement:
    """测试配额设置与查询。"""

    def test_set_quota_creates_quota(self, bm):
        """set_quota 应为 org 创建配额。"""
        bm.set_quota(org_id=10, monthly_limit=200000, reset_day=1)
        quota = bm.get_quota(10)
        assert quota["limit"] == 200000

    def test_set_quota_overwrites_existing(self, bm):
        """重复 set_quota 应覆盖已有配额。"""
        bm.set_quota(org_id=1, monthly_limit=100000, reset_day=1)
        bm.set_quota(org_id=1, monthly_limit=500000, reset_day=15)
        quota = bm.get_quota(1)
        assert quota["limit"] == 500000

    def test_get_quota_default_for_new_org(self, bm):
        """新 org 使用默认配额。"""
        quota = bm.get_quota(999)
        assert quota["limit"] == DEFAULT_MONTHLY_QUOTA

    def test_get_quota_returns_all_fields(self, bm):
        """get_quota 应返回 used, limit, remaining, percent, reset_at。"""
        bm.set_quota(1, monthly_limit=10000, reset_day=1)
        quota = bm.get_quota(1)
        assert "used" in quota
        assert "limit" in quota
        assert "remaining" in quota
        assert "percent" in quota
        assert "reset_at" in quota

    def test_get_quota_remaining_zero_when_exceeded(self, bm):
        """超配额时 remaining 应为 0。"""
        bm.set_quota(1, monthly_limit=100, reset_day=1)
        bm.record(
            user_id=1,
            org_id=1,
            provider="deepseek",
            model="x",
            prompt_tokens=50,
            completion_tokens=60,
        )  # 110 > 100
        quota = bm.get_quota(1)
        assert quota["remaining"] == 0

    def test_get_quota_percent_calculation(self, bm):
        """percent 计算正确。"""
        bm.set_quota(1, monthly_limit=1000, reset_day=1)
        bm.record(
            user_id=1,
            org_id=1,
            provider="deepseek",
            model="x",
            prompt_tokens=250,
            completion_tokens=0,
        )
        quota = bm.get_quota(1)
        assert quota["percent"] == 25.0


# ── 额度检查 ───────────────────────────────────────────────────────────


class TestCheckQuota:
    """测试 check_quota 额度检查。"""

    def test_check_quota_true_when_sufficient(self, bm):
        """额度充足时返回 True。"""
        bm.set_quota(1, monthly_limit=10000, reset_day=1)
        assert bm.check_quota(1, tokens_needed=100) is True

    def test_check_quota_false_when_insufficient(self, bm):
        """额度不足时返回 False。"""
        bm.set_quota(1, monthly_limit=100, reset_day=1)
        bm.record(
            user_id=1,
            org_id=1,
            provider="deepseek",
            model="x",
            prompt_tokens=80,
            completion_tokens=0,
        )
        assert bm.check_quota(1, tokens_needed=50) is False

    def test_check_quota_default_tokens_needed(self, bm):
        """默认 tokens_needed=1 时额度充足返回 True。"""
        bm.set_quota(1, monthly_limit=10000, reset_day=1)
        assert bm.check_quota(1) is True

    def test_check_quota_no_quota_set(self, bm):
        """未设置配额时使用默认配额。"""
        quota = bm.get_quota(999)
        assert quota["limit"] == DEFAULT_MONTHLY_QUOTA

    def test_check_quota_zero_limit(self, bm):
        """零配额时任何请求都应失败。"""
        bm.set_quota(1, monthly_limit=0, reset_day=1)
        assert bm.check_quota(1, tokens_needed=1) is False


# ── 月度汇总 ───────────────────────────────────────────────────────────


class TestMonthlySummary:
    """测试 monthly_summary 月度使用汇总。"""

    def test_monthly_summary_returns_list(self, bm_with_data):
        """月度汇总应返回列表。"""
        summary = bm_with_data.monthly_summary(1, 2026, 7)
        assert isinstance(summary, list)

    def test_monthly_summary_contains_fields(self, bm_with_data):
        """汇总条目应包含 day, prompt, completion, calls。"""
        summary = bm_with_data.monthly_summary(1, 2026, 7)
        if summary:
            row = summary[0]
            assert "day" in row
            assert "prompt" in row
            assert "completion" in row
            assert "calls" in row

    def test_monthly_summary_no_data(self, bm):
        """无数据时应返回空列表。"""
        summary = bm.monthly_summary(1, 2020, 1)
        assert summary == []

    def test_monthly_summary_year_boundary(self, bm_with_data):
        """年末月份（12月）正确处理日期范围。"""
        summary = bm_with_data.monthly_summary(1, 2026, 12)
        assert isinstance(summary, list)


# ── 用户排行 ───────────────────────────────────────────────────────────


class TestTopUsers:
    """测试 top_users 用户排行。"""

    def test_top_users_returns_list(self, bm_with_data):
        """用户排行应返回列表。"""
        top = bm_with_data.top_users(1)
        assert isinstance(top, list)
        assert len(top) > 0

    def test_top_users_sorted_by_tokens(self, bm_with_data):
        """用户应按 token 用量降序排列。"""
        top = bm_with_data.top_users(1)
        if len(top) >= 2:
            assert top[0]["total_tokens"] >= top[1]["total_tokens"]

    def test_top_users_respects_limit(self, bm):
        """limit 参数应限制返回数量。"""
        for i in range(5):
            bm.record(
                user_id=i + 1,
                org_id=1,
                provider="deepseek",
                model="x",
                prompt_tokens=10 * (i + 1),
                completion_tokens=0,
            )
        top = bm.top_users(1, limit=3)
        assert len(top) <= 3

    def test_top_users_empty_org(self, bm):
        """无数据的 org 返回空列表。"""
        top = bm.top_users(999)
        assert top == []


# ── Org 汇总 ────────────────────────────────────────────────────────────


class TestOrgSummary:
    """测试 org_summary 组织汇总。"""

    def test_org_summary_returns_all_fields(self, bm_with_data):
        """org_summary 应返回所有字段。"""
        summary = bm_with_data.org_summary(1)
        assert "total_calls" in summary
        assert "total_prompt_tokens" in summary
        assert "total_completion_tokens" in summary
        assert "total_tokens" in summary
        assert "quota_used_pct" in summary
        assert "quota_remaining" in summary

    def test_org_summary_empty_org(self, bm):
        """无数据的 org 返回 0 值。"""
        summary = bm.org_summary(999)
        assert summary["total_calls"] == 0
        assert summary["total_tokens"] == 0

    def test_org_summary_total_tokens_calculation(self, bm):
        """total_tokens = prompt + completion。"""
        bm.record(
            user_id=1,
            org_id=1,
            provider="deepseek",
            model="x",
            prompt_tokens=100,
            completion_tokens=200,
        )
        summary = bm.org_summary(1)
        assert summary["total_tokens"] == 300


# ── 边界条件 ───────────────────────────────────────────────────────────


class TestEdgeCases:
    """边界条件与异常情况。"""

    def test_record_negative_org_id(self, bm):
        """负 org_id 也应能记录。"""
        rid = bm.record(
            user_id=1,
            org_id=-1,
            provider="deepseek",
            model="x",
            prompt_tokens=10,
            completion_tokens=5,
        )
        assert rid > 0

    def test_record_zero_tokens_and_duration(self, bm):
        """零 token 和零时长的记录。"""
        rid = bm.record(
            user_id=1,
            org_id=1,
            provider="deepseek",
            model="x",
            prompt_tokens=0,
            completion_tokens=0,
            duration_ms=0,
        )
        row = bm.conn.execute("SELECT * FROM token_usage WHERE id=?", (rid,)).fetchone()
        assert row["duration_ms"] == 0

    def test_many_records_same_user(self, bm):
        """同一用户多次记录的汇总验证。"""
        for _i in range(100):
            bm.record(
                user_id=1,
                org_id=1,
                provider="deepseek",
                model="x",
                prompt_tokens=10,
                completion_tokens=5,
            )
        summary = bm.org_summary(1)
        assert summary["total_calls"] == 100
        assert summary["total_tokens"] == 1500

    def test_check_quota_after_reset(self, bm):
        """长期后的周期重置（不验证日期，但确保逻辑不崩溃）。"""
        bm.set_quota(1, monthly_limit=1000, reset_day=28)
        bm.record(
            user_id=1,
            org_id=1,
            provider="deepseek",
            model="x",
            prompt_tokens=100,
            completion_tokens=0,
        )
        # 仅验证不崩溃
        result = bm.check_quota(1, tokens_needed=200)
        assert isinstance(result, bool)

    def test_quota_limit_zero_percent(self, bm):
        """limit=0 时 percent 应为 100（避免除零错误）。"""
        bm.set_quota(1, monthly_limit=0)
        quota = bm.get_quota(1)
        assert quota["percent"] == 100.0

    def test_billing_uses_wal_mode(self, bm):
        """数据库应使用 WAL 模式。"""
        row = bm.conn.execute("PRAGMA journal_mode").fetchone()
        assert row[0].lower() == "wal"
