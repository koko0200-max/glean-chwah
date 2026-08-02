"""RBAC (Role-Based Access Control) for GleanChwah.

Provides both **role-level** and **resource-level** access control:

- ``require_role(role)`` — coarse-grained: "is the user at least an operator?"
- ``require_permission(resource, action)`` — fine-grained: "can the user
  write to the skills resource?"

Permission Matrix::

    Resource         │ admin │ operator │ viewer
    ─────────────────┼───────┼──────────┼───────
    agents           │  CRUD │   CR     │   R
    skills           │  CRUD │   CR     │   R
    knowledge_base   │  CRUD │   CRU    │   R
    documents        │  CRUD │   CRU    │   R
    memory           │  CRUD │   CR     │   R
    config           │   RU  │   R      │   R
    users            │  CRUD │   —      │   —
    plugins          │  CRUD │   CR     │   —
    learning         │  CRUD │   CRU    │   R
    orchestration    │  CRUD │   CRU    │   R
    audit            │   R   │   R      │   —

Usage::

    from gleanchwah.security.rbac import require_permission, require_role

    @app.post("/api/skills")
    async def create_skill(user=Depends(require_permission("skills", "create"))):
        ...

    @app.delete("/api/admin/users/{id}")
    async def delete_user(user=Depends(require_permission("users", "delete"))):
        ...
"""

from __future__ import annotations

import enum
import logging

from fastapi import Depends, HTTPException, Request

from gleanchwah.security.jwt import JWTManager, Role, TokenPayload

logger = logging.getLogger(__name__)

# ── Actions ────────────────────────────────────────────────────────────────


class Action(enum.StrEnum):
    """Standard CRUD actions."""

    CREATE = "create"
    READ = "read"
    UPDATE = "update"
    DELETE = "delete"


# ── Resources ──────────────────────────────────────────────────────────────


class Resource(enum.StrEnum):
    """Protected resource types."""

    AGENTS = "agents"
    SKILLS = "skills"
    KNOWLEDGE_BASE = "knowledge_base"
    DOCUMENTS = "documents"
    MEMORY = "memory"
    CONFIG = "config"
    USERS = "users"
    PLUGINS = "plugins"
    LEARNING = "learning"
    ORCHESTRATION = "orchestration"
    AUDIT = "audit"


# ── Permission Matrix ──────────────────────────────────────────────────────

# Matrix defines which actions each role can perform on each resource.
# Keys not present default to empty set (no access).
# Resource aliases map plural/singular forms to canonical Resource values.

_PERMISSION_MATRIX: dict[str, dict[str, set[str]]] = {
    Role.ADMIN: {
        Resource.AGENTS.value: {"create", "read", "update", "delete"},
        Resource.SKILLS.value: {"create", "read", "update", "delete"},
        Resource.KNOWLEDGE_BASE.value: {"create", "read", "update", "delete"},
        Resource.DOCUMENTS.value: {"create", "read", "update", "delete"},
        Resource.MEMORY.value: {"create", "read", "update", "delete"},
        Resource.CONFIG.value: {"read", "update"},
        Resource.USERS.value: {"create", "read", "update", "delete"},
        Resource.PLUGINS.value: {"create", "read", "update", "delete"},
        Resource.LEARNING.value: {"create", "read", "update", "delete"},
        Resource.ORCHESTRATION.value: {"create", "read", "update", "delete"},
        Resource.AUDIT.value: {"read"},
    },
    Role.OPERATOR: {
        Resource.AGENTS.value: {"create", "read"},
        Resource.SKILLS.value: {"create", "read"},
        Resource.KNOWLEDGE_BASE.value: {"create", "read", "update"},
        Resource.DOCUMENTS.value: {"create", "read", "update"},
        Resource.MEMORY.value: {"create", "read"},
        Resource.CONFIG.value: {"read"},
        Resource.PLUGINS.value: {"create", "read"},
        Resource.LEARNING.value: {"create", "read", "update"},
        Resource.ORCHESTRATION.value: {"create", "read", "update"},
        Resource.AUDIT.value: {"read"},
    },
    Role.VIEWER: {
        Resource.AGENTS.value: {"read"},
        Resource.SKILLS.value: {"read"},
        Resource.KNOWLEDGE_BASE.value: {"read"},
        Resource.DOCUMENTS.value: {"read"},
        Resource.MEMORY.value: {"read"},
        Resource.CONFIG.value: {"read"},
        Resource.LEARNING.value: {"read"},
        Resource.ORCHESTRATION.value: {"read"},
    },
}

# Resource name aliases (singular → canonical)
_RESOURCE_ALIASES: dict[str, str] = {
    "agent": Resource.AGENTS.value,
    "skill": Resource.SKILLS.value,
    "kb": Resource.KNOWLEDGE_BASE.value,
    "knowledge": Resource.KNOWLEDGE_BASE.value,
    "doc": Resource.DOCUMENTS.value,
    "document": Resource.DOCUMENTS.value,
    "mem": Resource.MEMORY.value,
    "plugin": Resource.PLUGINS.value,
    "learn": Resource.LEARNING.value,
    "orch": Resource.ORCHESTRATION.value,
    "orchestrate": Resource.ORCHESTRATION.value,
}

# ── Permission Check ───────────────────────────────────────────────────────


def _normalize_resource(resource: str) -> str:
    """Normalize a resource name to its canonical form."""
    r = resource.lower().strip()
    return _RESOURCE_ALIASES.get(r, r)


def has_permission(role: str, resource: str, action: str) -> bool:
    """Check whether a role has permission to perform an action on a resource.

    Args:
        role: Role name (admin / operator / viewer).
        resource: Resource name (accepts singular forms, e.g. "skill" → "skills").
        action: Action name (create / read / update / delete).

    Returns:
        True if the role is allowed, False otherwise.
    """
    canonical = _normalize_resource(resource)
    action_lower = action.lower().strip()
    if role not in _PERMISSION_MATRIX:
        # Fail closed: an unknown role grants no permissions. Log for visibility.
        logger.warning("has_permission: unknown role %r — denying by default", role)
        return False
    role_perms = _PERMISSION_MATRIX.get(role, {})
    allowed_actions = role_perms.get(canonical, set())
    return action_lower in allowed_actions


def get_permissions(role: str) -> dict[str, list[str]]:
    """Return all permissions for a given role.

    Returns:
        Dict mapping resource → sorted list of allowed actions.
    """
    role_perms = _PERMISSION_MATRIX.get(role, {})
    return {res: sorted(actions) for res, actions in role_perms.items()}


def list_roles() -> list[str]:
    """Return all defined roles (admin / operator / viewer)."""
    return list(_PERMISSION_MATRIX.keys())


def list_resources() -> list[str]:
    """Return all protected resource identifiers."""
    return [r.value for r in Resource]


def list_actions() -> list[str]:
    """Return all supported actions (create / read / update / delete)."""
    return [a.value for a in Action]


# ── JWT Manager singleton ─────────────────────────────────────────────────

_jwt: JWTManager | None = None


def get_jwt() -> JWTManager:
    global _jwt
    if _jwt is None:
        _jwt = JWTManager()
    return _jwt


def set_jwt(manager: JWTManager) -> None:
    """Inject a JWTManager (for testing or custom configuration)."""
    global _jwt
    _jwt = manager


# ── FastAPI Dependencies ─────────────────────────────────────────────────


def require_role(minimum_role: str = Role.VIEWER):
    """FastAPI dependency: require authenticated user with at least ``minimum_role``.

    Returns:
        ``TokenPayload`` if authenticated, raises 401/403 otherwise.
    """

    async def dependency(request: Request) -> TokenPayload:
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            raise HTTPException(
                status_code=401,
                detail="Missing Bearer token",
                headers={"WWW-Authenticate": "Bearer"},
            )

        token = auth_header[7:]
        jwt = get_jwt()
        payload = jwt.verify(token)

        if payload is None:
            raise HTTPException(status_code=401, detail="Invalid or expired token")

        if minimum_role and not Role.at_least(payload.role, minimum_role):
            logger.warning(
                "Role escalation attempt: %s (role=%s) tried %s endpoint",
                payload.sub,
                payload.role,
                request.url.path,
            )
            raise HTTPException(status_code=403, detail=f"Requires role: {minimum_role}")

        return payload

    return Depends(dependency)


def require_permission(resource: str, action: str):
    """FastAPI dependency: require a specific permission on a resource.

    Fine-grained authorization that checks the permission matrix.

    Args:
        resource: Resource name (e.g. "skills", "users", "knowledge_base").
                  Accepts singular aliases ("skill", "kb", "doc").
        action: Action name ("create", "read", "update", "delete").

    Usage::

        @app.post("/api/skills")
        async def create_skill(user=Depends(require_permission("skills", "create"))):
            ...

        @app.delete("/api/users/{id}")
        async def delete_user(user=Depends(require_permission("users", "delete"))):
            ...

    Returns:
        ``TokenPayload`` if authorized, raises 401/403 otherwise.
    """

    async def dependency(request: Request) -> TokenPayload:
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            raise HTTPException(
                status_code=401,
                detail="Missing Bearer token",
                headers={"WWW-Authenticate": "Bearer"},
            )

        token = auth_header[7:]
        jwt = get_jwt()
        payload = jwt.verify(token)

        if payload is None:
            raise HTTPException(status_code=401, detail="Invalid or expired token")

        if not has_permission(payload.role, resource, action):
            canonical = _normalize_resource(resource)
            logger.warning(
                "Permission denied: %s (role=%s) attempted %s:%s on %s",
                payload.sub,
                payload.role,
                canonical,
                action,
                request.url.path,
            )
            raise HTTPException(
                status_code=403,
                detail=f"Permission denied: {payload.role} cannot {action} {canonical}",
            )

        return payload

    return Depends(dependency)


def get_current_user(request: Request) -> TokenPayload | None:
    """Non-enforcing helper: returns payload or None if unauthenticated."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return None
    token = auth_header[7:]
    jwt = get_jwt()
    return jwt.verify(token)
