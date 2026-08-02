"""billing_routes.py 单元测试 — FastAPI 计费 API 端点。"""

from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

# ── Fixtures ───────────────────────────────────────────────────────────


@pytest.fixture
def mock_billing_manager():
    """模拟 BillingManager。"""
    bm = MagicMock()
    bm.get_quota.return_value = {
        "used": 5000,
        "limit": 100000,
        "remaining": 95000,
        "percent": 5.0,
        "reset_at": "2026-08-01",
    }
    bm.monthly_summary.return_value = [
        {"day": "2026-07-01", "prompt": 100, "completion": 50, "calls": 3},
        {"day": "2026-07-02", "prompt": 200, "completion": 100, "calls": 5},
    ]
    bm.top_users.return_value = [
        {"user_id": 1, "total_tokens": 500, "calls": 10},
        {"user_id": 2, "total_tokens": 300, "calls": 7},
    ]
    bm.org_summary.return_value = {
        "total_calls": 50,
        "total_prompt_tokens": 10000,
        "total_completion_tokens": 5000,
        "total_tokens": 15000,
        "quota_used_pct": 15.0,
        "quota_remaining": 85000,
    }
    bm._db_path = "/test/billing.db"
    return bm


@pytest.fixture
def mock_require_permission():
    """模拟 require_permission 依赖。"""

    async def _dep():
        return "test_user"

    return _dep


@pytest.fixture(autouse=True)
def reset_module_globals():
    """每次测试前重置模块全局变量。"""
    import gleanchwah.enterprise.billing_routes as br_mod

    br_mod._billing_manager = None
    yield
    br_mod._billing_manager = None


# ── 初始化 ─────────────────────────────────────────────────────────────


class TestInit:
    """测试路由初始化。"""

    def test_init_billing_routes_sets_global(self, mock_billing_manager):
        """init_billing_routes 应设置模块级 _billing_manager。"""
        from gleanchwah.enterprise.billing_routes import init_billing_routes

        init_billing_routes(mock_billing_manager)
        import gleanchwah.enterprise.billing_routes as br_mod

        assert br_mod._billing_manager is mock_billing_manager

    def test_get_billing_not_initialized_raises(self):
        """未初始化时 _get_billing 应抛 HTTP 503。"""
        from gleanchwah.enterprise.billing_routes import _get_billing

        with pytest.raises(HTTPException) as exc:
            _get_billing()
        assert exc.value.status_code == 503


# ── /health ────────────────────────────────────────────────────────────


class TestHealthEndpoint:
    """测试健康检查端点。"""

    @pytest.mark.asyncio
    async def test_health_healthy(self, mock_billing_manager):
        """已初始化时返回 healthy。"""
        from gleanchwah.enterprise.billing_routes import health, init_billing_routes

        init_billing_routes(mock_billing_manager)
        result = await health()
        assert result["status"] == "healthy"
        assert "/test/billing.db" in result["db"]

    @pytest.mark.asyncio
    async def test_health_not_configured(self):
        """未初始化时返回 not_configured。"""
        from gleanchwah.enterprise.billing_routes import health

        result = await health()
        assert result["status"] == "not_configured"


# ── GET /quota ─────────────────────────────────────────────────────────


class TestGetQuotaEndpoint:
    """测试 GET /quota 端点。"""

    @pytest.mark.asyncio
    async def test_get_quota_returns_quota_response(
        self, mock_billing_manager, mock_require_permission
    ):
        """成功时返回 QuotaResponse。"""
        from gleanchwah.enterprise.billing_routes import get_quota, init_billing_routes

        init_billing_routes(mock_billing_manager)
        result = await get_quota(org_id=1, user=await mock_require_permission())
        assert result.used == 5000
        assert result.limit == 100000
        assert result.remaining == 95000

    @pytest.mark.asyncio
    async def test_get_quota_default_org_id(self, mock_billing_manager, mock_require_permission):
        """默认 org_id=1。"""
        from gleanchwah.enterprise.billing_routes import get_quota, init_billing_routes

        init_billing_routes(mock_billing_manager)
        result = await get_quota(org_id=1, user=await mock_require_permission())
        assert result is not None
        mock_billing_manager.get_quota.assert_called_with(1)


# ── POST /quota ───────────────────────────────────────────────────────


class TestSetQuotaEndpoint:
    """测试 POST /quota 端点。"""

    @pytest.mark.asyncio
    async def test_set_quota_success(self, mock_billing_manager, mock_require_permission):
        """设置配额应返回成功响应。"""
        from gleanchwah.enterprise.billing_routes import (
            QuotaSetRequest,
            init_billing_routes,
            set_quota,
        )

        init_billing_routes(mock_billing_manager)
        req = QuotaSetRequest(org_id=1, monthly_limit=500000, reset_day=15)
        result = await set_quota(req, user=await mock_require_permission())
        assert result["status"] == "ok"
        assert result["org_id"] == 1
        assert result["monthly_limit"] == 500000
        mock_billing_manager.set_quota.assert_called_with(1, 500000, 15)


# ── GET /usage/monthly ────────────────────────────────────────────────


class TestMonthlyUsageEndpoint:
    """测试月度使用量端点。"""

    @pytest.mark.asyncio
    async def test_monthly_usage_returns_list(self, mock_billing_manager, mock_require_permission):
        """月度使用量应返回列表。"""
        from gleanchwah.enterprise.billing_routes import init_billing_routes, monthly_usage

        init_billing_routes(mock_billing_manager)
        result = await monthly_usage(
            org_id=1, year=2026, month=7, user=await mock_require_permission()
        )
        assert isinstance(result, list)
        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_monthly_usage_default_date(self, mock_billing_manager, mock_require_permission):
        """year=0 或 month=0 时使用当前日期。"""
        from gleanchwah.enterprise.billing_routes import init_billing_routes, monthly_usage

        init_billing_routes(mock_billing_manager)
        result = await monthly_usage(
            org_id=1, year=0, month=0, user=await mock_require_permission()
        )
        assert isinstance(result, list)
        # 应该用当前年月调用 monthly_summary
        called_year = mock_billing_manager.monthly_summary.call_args[0][1]
        called_month = mock_billing_manager.monthly_summary.call_args[0][2]
        assert called_year >= 2026
        assert 1 <= called_month <= 12


# ── GET /usage/top-users ──────────────────────────────────────────────


class TestTopUsersEndpoint:
    """测试 Top Users 端点。"""

    @pytest.mark.asyncio
    async def test_top_users_returns_list(self, mock_billing_manager, mock_require_permission):
        """Top Users 应返回列表。"""
        from gleanchwah.enterprise.billing_routes import init_billing_routes, top_users

        init_billing_routes(mock_billing_manager)
        result = await top_users(org_id=1, limit=5, user=await mock_require_permission())
        assert isinstance(result, list)
        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_top_users_respects_limit(self, mock_billing_manager, mock_require_permission):
        """limit 应传递给 BillingManager。"""
        from gleanchwah.enterprise.billing_routes import init_billing_routes, top_users

        init_billing_routes(mock_billing_manager)
        await top_users(org_id=1, limit=20, user=await mock_require_permission())
        mock_billing_manager.top_users.assert_called_with(1, 20)


# ── GET /summary ──────────────────────────────────────────────────────


class TestOrgSummaryEndpoint:
    """测试组织汇总端点。"""

    @pytest.mark.asyncio
    async def test_org_summary_returns_summary(self, mock_billing_manager, mock_require_permission):
        """组织汇总应返回 OrgSummaryResponse。"""
        from gleanchwah.enterprise.billing_routes import init_billing_routes, org_summary

        init_billing_routes(mock_billing_manager)
        result = await org_summary(org_id=1, user=await mock_require_permission())
        assert result.total_calls == 50
        assert result.total_tokens == 15000
        assert result.quota_remaining == 85000


# ── 边界条件 ───────────────────────────────────────────────────────────


class TestEdgeCases:
    """边界条件测试。"""

    @pytest.mark.asyncio
    async def test_quota_set_request_validation(self):
        """QuotaSetRequest 应验证字段约束。"""
        from gleanchwah.enterprise.billing_routes import QuotaSetRequest

        # 合法的请求
        req = QuotaSetRequest(org_id=1, monthly_limit=100000, reset_day=1)
        assert req.org_id == 1

        # org_id 必须 >= 1
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            QuotaSetRequest(org_id=0, monthly_limit=100000)

    @pytest.mark.asyncio
    async def test_reset_day_out_of_range(self):
        """reset_day 超出 1-28 应触发验证错误。"""
        from pydantic import ValidationError

        from gleanchwah.enterprise.billing_routes import QuotaSetRequest

        with pytest.raises(ValidationError):
            QuotaSetRequest(org_id=1, monthly_limit=100000, reset_day=29)
