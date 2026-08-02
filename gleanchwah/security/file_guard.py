"""file_guard — 文件访问控制守卫.

参考竞品 OpenHands/Devin 的安全沙箱增强，提供:
  1. 路径白名单/黑名单控制
  2. 文件操作权限矩阵 (read/write/create/delete)
  3. 临时授权令牌机制
  4. 操作审计日志
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class FileAccessPolicy:
    """文件访问策略."""

    allowed_paths: list[Path] = field(default_factory=list)
    blocked_paths: list[Path] = field(default_factory=list)
    allow_read: bool = True
    allow_write: bool = False
    allow_create: bool = False
    allow_delete: bool = False
    max_file_size_mb: int = 100
    blocked_extensions: list[str] = field(
        default_factory=lambda: [
            ".exe",
            ".dll",
            ".so",
            ".dylib",
            ".sh",
            ".bat",
            ".cmd",
            ".ps1",
            ".vbs",
            ".jar",
            ".class",
            ".pyc",
        ]
    )

    def is_path_allowed(self, path: Path) -> bool:
        abs_path = path.resolve()
        for blocked in self.blocked_paths:
            try:
                abs_path.relative_to(blocked.resolve())
                return False
            except ValueError:
                continue
        if not self.allowed_paths:
            return True
        for allowed in self.allowed_paths:
            try:
                abs_path.relative_to(allowed.resolve())
                return True
            except ValueError:
                continue
        return False

    def is_extension_allowed(self, path: Path) -> bool:
        return path.suffix.lower() not in self.blocked_extensions


@dataclass
class AccessGrant:
    """临时授权令牌."""

    path: Path
    operations: list[str]
    expires_at: datetime
    token: str = ""

    def is_valid(self) -> bool:
        return datetime.now() < self.expires_at

    def allows(self, operation: str) -> bool:
        return self.is_valid() and operation in self.operations


class FileGuard:
    """文件访问控制守卫.

    在 HardenedSandbox 之上增加文件级别的访问控制:
    - 路径白名单/黑名单
    - 操作权限矩阵
    - 临时授权令牌
    - 操作审计
    """

    def __init__(self, policy: FileAccessPolicy | None = None) -> None:
        self._policy = policy or FileAccessPolicy()
        self._grants: dict[str, AccessGrant] = {}
        self._audit_log: list[dict[str, Any]] = []

    def check_access(self, path: str | Path, operation: str) -> tuple[bool, str]:
        """检查文件访问是否允许，返回 (allowed, reason)."""
        p = Path(path)
        abs_path = p.resolve()

        grant = self._find_grant(abs_path)
        if grant and grant.allows(operation):
            self._audit(abs_path, operation, True, "grant")
            return True, "Access granted by temporary token"

        if not self._policy.is_path_allowed(p):
            self._audit(abs_path, operation, False, "path_blocked")
            return False, f"Path '{abs_path}' is not in allowed paths"

        if not self._policy.is_extension_allowed(p):
            self._audit(abs_path, operation, False, "extension_blocked")
            return False, f"Extension '{p.suffix}' is blocked"

        op_allowed = {
            "read": self._policy.allow_read,
            "write": self._policy.allow_write,
            "create": self._policy.allow_create,
            "delete": self._policy.allow_delete,
        }
        if not op_allowed.get(operation, False):
            self._audit(abs_path, operation, False, "operation_not_allowed")
            return False, f"Operation '{operation}' is not allowed by policy"

        if operation in ("read",) and abs_path.exists():
            size_mb = abs_path.stat().st_size / (1024 * 1024)
            if size_mb > self._policy.max_file_size_mb:
                self._audit(abs_path, operation, False, "size_exceeded")
                return (
                    False,
                    f"File size {size_mb:.1f}MB exceeds limit {self._policy.max_file_size_mb}MB",
                )

        self._audit(abs_path, operation, True, "policy")
        return True, "Access allowed by policy"

    def grant_temporary(
        self,
        path: str | Path,
        operations: list[str],
        duration_seconds: int = 300,
    ) -> str:
        """授予临时访问令牌."""
        import uuid

        token = str(uuid.uuid4())
        grant = AccessGrant(
            path=Path(path).resolve(),
            operations=operations,
            expires_at=datetime.now() + timedelta(seconds=duration_seconds),
            token=token,
        )
        self._grants[token] = grant
        logger.info(
            "FileGuard: granted temporary access to %s for %d seconds", path, duration_seconds
        )
        return token

    def revoke_grant(self, token: str) -> bool:
        """撤销临时访问令牌."""
        if token in self._grants:
            del self._grants[token]
            return True
        return False

    def get_audit_log(self, limit: int = 100) -> list[dict[str, Any]]:
        return self._audit_log[-limit:]

    def _find_grant(self, path: Path) -> AccessGrant | None:
        for grant in self._grants.values():
            if grant.path == path and grant.is_valid():
                return grant
        return None

    def _audit(self, path: Path, operation: str, allowed: bool, reason: str) -> None:
        self._audit_log.append(
            {
                "path": str(path),
                "operation": operation,
                "allowed": allowed,
                "reason": reason,
                "timestamp": datetime.now().isoformat(),
            }
        )

    def cleanup_expired_grants(self) -> int:
        """清理过期令牌，返回清理数量."""
        expired = [token for token, grant in self._grants.items() if not grant.is_valid()]
        for token in expired:
            del self._grants[token]
        return len(expired)
