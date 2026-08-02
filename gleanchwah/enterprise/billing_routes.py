"""Billing API routes — usage tracking and quota management.

Provides:
    - GET  /api/billing/quota           — current org quota status
    - GET  /api/billing/usage/monthly   — monthly usage breakdown
    - GET  /api/billing/usage/top-users — top token consumers
    - GET  /api/billing/summary         — org lifetime summary
    - POST /api/billing/quota           — set org quota (admin only)
    - GET  /api/billing/health          — billing service health check
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from gleanchwah.enterprise.billing import BillingManager
from gleanchwah.security.rbac import require_permission

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/billing", tags=["Billing"])

# ── Globals ────────────────────────────────────────────────────────────────

_billing_manager: BillingManager | None = None


def init_billing_routes(billing_manager: BillingManager) -> None:
    """Initialize billing route globals.  Call once at app startup."""
    global _billing_manager
    _billing_manager = billing_manager
    logger.info("Billing routes initialized")


def _get_billing() -> BillingManager:
    if _billing_manager is None:
        raise HTTPException(status_code=503, detail="Billing service not configured")
    return _billing_manager


# ── Models ─────────────────────────────────────────────────────────────────


class QuotaSetRequest(BaseModel):
    org_id: int = Field(..., ge=1)
    monthly_limit: int = Field(..., ge=0, description="Monthly token limit")
    reset_day: int = Field(1, ge=1, le=28, description="Billing cycle reset day")


class QuotaResponse(BaseModel):
    used: int
    limit: int
    remaining: int
    percent: float
    reset_at: str


class OrgSummaryResponse(BaseModel):
    total_calls: int
    total_prompt_tokens: int
    total_completion_tokens: int
    total_tokens: int
    quota_used_pct: float
    quota_remaining: int


# ── Routes ─────────────────────────────────────────────────────────────────


@router.get("/health")
async def health() -> dict[str, Any]:
    """Billing service health check."""
    try:
        bm = _get_billing()
        return {"status": "healthy", "db": str(bm._db_path)}
    except HTTPException:
        return {"status": "not_configured"}


@router.get("/quota", response_model=QuotaResponse)
async def get_quota(
    org_id: int = Query(1, ge=1),
    user=require_permission("config", "read"),
) -> Any:
    """Get current quota status for an org."""
    bm = _get_billing()
    quota = bm.get_quota(org_id)
    return QuotaResponse(**quota)


@router.post("/quota", status_code=201)
async def set_quota(
    req: QuotaSetRequest,
    user=require_permission("config", "update"),
) -> dict[str, Any]:
    """Set monthly quota for an org (admin only)."""
    bm = _get_billing()
    bm.set_quota(req.org_id, req.monthly_limit, req.reset_day)
    logger.info(
        "Quota set: org=%d limit=%d reset_day=%d by=%s",
        req.org_id,
        req.monthly_limit,
        req.reset_day,
        user,
    )
    return {"status": "ok", "org_id": req.org_id, "monthly_limit": req.monthly_limit}


@router.get("/usage/monthly")
async def monthly_usage(
    org_id: int = Query(1, ge=1),
    year: int = Query(0, ge=2020, le=2100),
    month: int = Query(0, ge=1, le=12),
    user=require_permission("config", "read"),
) -> list[dict[str, Any]]:
    """Daily token usage for a specific month."""
    bm = _get_billing()
    if year == 0 or month == 0:
        from datetime import datetime

        now = datetime.now()
        year, month = now.year, now.month
    return bm.monthly_summary(org_id, year, month)


@router.get("/usage/top-users")
async def top_users(
    org_id: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    user=require_permission("config", "read"),
) -> list[dict[str, Any]]:
    """Top token consumers in the org."""
    bm = _get_billing()
    return bm.top_users(org_id, limit)


@router.get("/summary", response_model=OrgSummaryResponse)
async def org_summary(
    org_id: int = Query(1, ge=1),
    user=require_permission("config", "read"),
) -> Any:
    """Lifetime usage summary for an org."""
    bm = _get_billing()
    summary = bm.org_summary(org_id)
    return OrgSummaryResponse(**summary)
