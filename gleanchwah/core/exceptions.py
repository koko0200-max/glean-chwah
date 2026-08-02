"""Unified exception hierarchy for GleanChwah.

Every GleanChwah-specific exception inherits from ``GleanChwahError``,
making it easy to catch all framework errors in one ``except`` clause
while still differentiating specific failures.

Usage::

    try:
        await agent.run(query)
    except GleanChwahError as e:
        logger.error("%s [%s]", e.message, e.error_code)
    except Exception as _exc:
        # Truly unexpected — crash-worthy
        raise

Naming convention: ``<Domain><Failure>Error`` (e.g. ``AgentRunError``,
``SkillNotFoundError``, ``ConfigValidationError``).
"""

from __future__ import annotations

from typing import Any


class GleanChwahError(Exception):
    """Base for all GleanChwah-specific exceptions.

    Attributes:
        message: Human-readable description (ZH/EN via i18n).
        error_code: Machine-readable code for alerting / dashboards.
        details: Optional structured context (dict).
    """

    def __init__(
        self,
        message: str,
        error_code: str = "E000",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        """Serialise for API error responses."""
        return {
            "error": self.error_code,
            "message": self.message,
            "details": self.details,
        }


# ── Agent / Runtime errors ──────────────────────────────────────────


class AgentRunError(GleanChwahError):
    """Agent failed during task execution (LLM error, tool crash, …)."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, error_code="E100", details=details)


class AgentBusyError(GleanChwahError):
    """Agent is already processing another request (re-entrancy guard)."""

    def __init__(self, agent_id: str = "") -> None:
        super().__init__(
            f"Agent '{agent_id}' is already running" if agent_id else "Agent is already running",
            error_code="E101",
            details={"agent_id": agent_id} if agent_id else {},
        )


class ConfigurationError(GleanChwahError):
    """Missing or invalid configuration."""

    def __init__(self, message: str, key: str = "") -> None:
        super().__init__(
            message,
            error_code="E200",
            details={"key": key} if key else {},
        )


class ModelError(GleanChwahError):
    """LLM backend returned an error or timed out."""

    def __init__(self, message: str, provider: str = "", model: str = "") -> None:
        super().__init__(
            message,
            error_code="E300",
            details={"provider": provider, "model": model},
        )


class RateLimitError(GleanChwahError):
    """LLM rate limit hit."""

    def __init__(self, retry_after: float = 0.0) -> None:
        super().__init__(
            f"Rate limit exceeded — retry after {retry_after:.0f}s",
            error_code="E301",
            details={"retry_after": retry_after},
        )


# ── Skill errors ─────────────────────────────────────────────────────


class SkillNotFoundError(GleanChwahError):
    """Requested skill is not registered."""

    def __init__(self, skill_name: str) -> None:
        super().__init__(
            f"Skill '{skill_name}' not found",
            error_code="E400",
            details={"skill": skill_name},
        )


class SkillExecutionError(GleanChwahError):
    """Skill raised an exception during execution."""

    def __init__(self, skill_name: str, original: str = "") -> None:
        super().__init__(
            f"Skill '{skill_name}' execution failed: {original}",
            error_code="E401",
            details={"skill": skill_name, "original_error": original},
        )


class SkillValidationError(GleanChwahError):
    """Skill argument validation failed."""

    def __init__(self, skill_name: str, reason: str = "") -> None:
        super().__init__(
            f"Skill '{skill_name}' argument error: {reason}",
            error_code="E402",
            details={"skill": skill_name, "reason": reason},
        )


# ── Memory / Storage errors ─────────────────────────────────────────


class MemoryStoreError(GleanChwahError):
    """Memory persistence operation failed."""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code="E500")


class DatabaseError(GleanChwahError):
    """General database failure (connection, migration, integrity)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code="E501")


# ── Security errors ──────────────────────────────────────────────────


class AuthenticationError(GleanChwahError):
    """User is not authenticated or token is invalid."""

    def __init__(self, message: str = "Authentication required") -> None:
        super().__init__(message, error_code="E600")


class AuthorizationError(GleanChwahError):
    """User lacks permission for the requested resource."""

    def __init__(self, resource: str = "", action: str = "") -> None:
        msg = "Permission denied"
        details = {}
        if resource:
            details["resource"] = resource
            msg = f"Permission denied: {resource}"
            if action:
                details["action"] = action
                msg = f"Permission denied: {action} on {resource}"
        super().__init__(msg, error_code="E601", details=details)


class TokenExpiredError(AuthenticationError):
    """JWT / access token has expired."""

    def __init__(self) -> None:
        super().__init__("Token expired — please re-authenticate")


class PluginSecurityError(GleanChwahError):
    """Plugin failed security checks (signature, namespace, scan)."""

    def __init__(self, plugin_name: str, stage: str = "") -> None:
        super().__init__(
            f"Plugin '{plugin_name}' rejected at {stage} stage",
            error_code="E700",
            details={"plugin": plugin_name, "stage": stage},
        )


# ── Enterprise errors ───────────────────────────────────────────────


class QuotaExceededError(GleanChwahError):
    """Tenant token quota exhausted."""

    def __init__(self, used: int = 0, limit: int = 0) -> None:
        super().__init__(
            f"Quota exceeded ({used}/{limit}) — upgrade or wait for reset",
            error_code="E800",
            details={"used": used, "limit": limit},
        )


class TenantNotFoundError(GleanChwahError):
    """Multi-tenant lookup failed."""

    def __init__(self, tenant_id: str = "") -> None:
        super().__init__(
            f"Tenant '{tenant_id}' not found",
            error_code="E801",
            details={"tenant_id": tenant_id},
        )


# ── Document / RAG errors ───────────────────────────────────────────


class DocumentParseError(GleanChwahError):
    """Document parsing failed (unsupported format, corruption, …)."""

    def __init__(self, path: str = "", reason: str = "") -> None:
        msg = f"Document parse error: {reason}" if reason else "Document parse error"
        super().__init__(msg, error_code="E900", details={"path": path, "reason": reason})
