"""Multi-tenant package — users, orgs, isolation, rate limiting, skill market, shared memory, agent templates, collaboration dashboard."""

from gleanchwah.multi_tenant.agent_templates import BUILTIN_TEMPLATES, AgentTemplateManager
from gleanchwah.multi_tenant.collab_dashboard import CollaborationDashboard
from gleanchwah.multi_tenant.db import (
    create_engine_from_url,
    get_database_url,
    run_migrations,
    seed_default_data,
)
from gleanchwah.multi_tenant.isolation import (
    OrgScope,
    clear_org,
    get_current_org,
    inject_org_filter,
    require_org,
    set_org,
)
from gleanchwah.multi_tenant.orgs import Organization, OrgManager
from gleanchwah.multi_tenant.rate_limit import RateLimiter, RateLimitMiddleware, TokenBucket
from gleanchwah.multi_tenant.shared_memory import SharedMemory
from gleanchwah.multi_tenant.skill_market import SkillMarket
from gleanchwah.multi_tenant.users import User, UserManager, _hash_password, _verify_password

__all__ = [
    "UserManager",
    "User",
    "_hash_password",
    "_verify_password",
    "OrgManager",
    "Organization",
    "get_current_org",
    "set_org",
    "clear_org",
    "OrgScope",
    "require_org",
    "inject_org_filter",
    "RateLimiter",
    "RateLimitMiddleware",
    "TokenBucket",
    "get_database_url",
    "create_engine_from_url",
    "run_migrations",
    "seed_default_data",
    "SkillMarket",
    "SharedMemory",
    "AgentTemplateManager",
    "BUILTIN_TEMPLATES",
    "CollaborationDashboard",
]
