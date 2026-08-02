"""Security helpers for GleanChwah (secret management, signing, vaults).

The package re-exports its public surface so callers can do::

    from gleanchwah.security import SecretVault, PromptGuard, JWTManager
"""

from gleanchwah.security.audit import AuditLogger, AuditMiddleware
from gleanchwah.security.file_guard import FileAccessPolicy, FileGuard
from gleanchwah.security.jwt import JWTManager, TokenPayload
from gleanchwah.security.prompt_guard import GuardResult, PromptGuard
from gleanchwah.security.rbac import (
    Role,
    get_current_user,
    has_permission,
    require_permission,
    require_role,
)
from gleanchwah.security.safe_subprocess import UnsafeShellError, exec_shell, run
from gleanchwah.security.secrets import SecretResolution, SecretVault, redact, resolve_secret
from gleanchwah.security.skill_scanner import ScanResult, SecurityFinding, SkillScanner

__all__ = [
    "AuditLogger",
    "AuditMiddleware",
    "FileAccessPolicy",
    "FileGuard",
    "GuardResult",
    "JWTManager",
    "PromptGuard",
    "Role",
    "ScanResult",
    "SecretResolution",
    "SecretVault",
    "SecurityFinding",
    "SkillScanner",
    "TokenPayload",
    "UnsafeShellError",
    "exec_shell",
    "get_current_user",
    "has_permission",
    "redact",
    "require_permission",
    "require_role",
    "resolve_secret",
    "run",
]
