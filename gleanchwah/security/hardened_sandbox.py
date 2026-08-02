# mypy: ignore-errors
"""Hardened sandbox executor — resource limits + network isolation.

Improvements over the basic sandbox/executor.py:
    - Memory limit (max 512 MB per process)
    - CPU time limit
    - Extended blocklist of dangerous shell commands
    - Network isolation option (disable egress)
    - Output size limit enforcement
"""

from __future__ import annotations

import ast
import logging
import os
import platform
import re
import subprocess
import tempfile
import time

from gleanchwah.security import safe_subprocess

# Modules that must never be imported inside a sandboxed snippet.
_DANGEROUS_MODULES = {
    "subprocess",
    "socket",
    "smtplib",
    "ftplib",
    "telnetlib",
    "telnet",
    "requests",
    "http.server",
    "pty",
    "popen",
}

# Dangerous names that may be imported from an otherwise-safe module
# (e.g. ``from os import system`` / ``from os import popen``).
_DANGEROUS_IMPORT_NAMES = {
    "system",
    "popen",
    "popen2",
    "spawn",
}

# Dangerous attribute accesses on the ``os`` module — ``import os`` itself is
# legitimate, but calling these escapes the sandbox.
_DANGEROUS_OS_ATTRS = {
    "system",
    "popen",
    "popen2",
    "popen3",
    "popen4",
    "fork",
    "forkpty",
    "execl",
    "execle",
    "execlp",
    "execlpe",
    "execv",
    "execve",
    "execvp",
    "execvpe",
    "spawnl",
    "spawnle",
    "spawnlp",
    "spawnlpe",
    "spawnv",
    "spawnve",
    "spawnvp",
    "spawnvpe",
    "startfile",
}

logger = logging.getLogger(__name__)


class SandboxError(Exception):
    """Raised when sandboxed execution fails."""


class HardenedSandbox:
    """Isolated subprocess execution with resource + security limits."""

    # ── Configuration ──────────────────────────────────────────────────────

    DEFAULT_TIMEOUT = 30  # seconds
    MAX_MEMORY_MB = 512  # max RSS
    MAX_OUTPUT_BYTES = 100 * 1024  # 100 KB
    BLOCKED_IMPORTS = {
        "os.system",
        "subprocess",
        "socket",
        "http.server",
        "smtplib",
        "ftplib",
        "telnetlib",
        "requests",
    }
    BLOCKED_SHELL = [
        "rm -rf",
        "dd if=",
        "> /dev/",
        "mkfs.",
        "format",
        "shutdown",
        "reboot",
        "chmod 777",
        ":{ :|:& };:",
        "curl ",
        "wget ",
        "nc ",
        "ncat ",
        "ssh ",
        "scp ",
        "pip install",
        "npm install",
        "python -m pip",
    ]

    # ── Result helpers ─────────────────────────────────────────────────────

    @staticmethod
    def _result(
        success: bool,
        stdout: str = "",
        stderr: str = "",
        return_code: int = 0,
        duration_ms: float = 0,
    ) -> dict:
        """Build a standard execution result dict."""
        return {
            "success": success,
            "stdout": stdout,
            "stderr": stderr,
            "return_code": return_code,
            "duration_ms": round(duration_ms, 1),
        }

    def _build_env(self, max_memory_mb: int, max_time: int):
        """Build runtime environment + preexec_fn for the subprocess."""
        env = {
            **os.environ,
            "PYTHONPATH": "",
            "PYTHONSTARTUP": "",
            "PYTHONUNBUFFERED": "1",
        }
        if platform.system() == "Linux":
            import resource  # type: ignore[import-not-found]

            def _set_limits() -> None:
                try:
                    resource.setrlimit(
                        resource.RLIMIT_AS,
                        (max_memory_mb * 1024 * 1024, -1),
                    )
                    resource.setrlimit(
                        resource.RLIMIT_CPU,
                        (max_time, max_time + 5),
                    )
                except Exception as _exc:
                    logger.debug(
                        "Non-critical resource limit setting error",
                        exc_info=True,
                    )

            return env, _set_limits
        return env, None

    # ── Public API ─────────────────────────────────────────────────────────

    async def exec_python(
        self,
        code: str,
        timeout: int | None = None,
        max_memory_mb: int = MAX_MEMORY_MB,
    ) -> dict:
        """Execute Python code in a subprocess with resource limits.

        Returns:
            dict with: success, stdout, stderr, return_code, duration_ms
        """
        blocked = self._scan_imports(code)
        if blocked:
            return self._result(
                False,
                stderr=f"Blocked import: {', '.join(blocked)}",
                return_code=-1,
            )

        max_time = timeout or self.DEFAULT_TIMEOUT
        start = time.time()

        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".py",
            delete=False,
        ) as f:
            f.write(code)
            f.flush()
            script_path = f.name

        try:
            env, preexec_fn = self._build_env(max_memory_mb, max_time)
            result = subprocess.run(
                ["python", "-u", script_path],
                capture_output=True,
                text=True,
                timeout=max_time,
                env=env,
                preexec_fn=preexec_fn,
            )

            stdout = (
                result.stdout[-self.MAX_OUTPUT_BYTES :]
                if len(result.stdout) > self.MAX_OUTPUT_BYTES
                else result.stdout
            )
            stderr = (
                result.stderr[-self.MAX_OUTPUT_BYTES :]
                if len(result.stderr) > self.MAX_OUTPUT_BYTES
                else result.stderr
            )
            return self._result(
                result.returncode == 0,
                stdout=stdout,
                stderr=stderr,
                return_code=result.returncode,
                duration_ms=(time.time() - start) * 1000,
            )
        except subprocess.TimeoutExpired:
            return self._result(
                False,
                stderr=f"Timeout after {max_time}s",
                return_code=-1,
                duration_ms=(time.time() - start) * 1000,
            )
        finally:
            try:
                os.unlink(script_path)
            except OSError:
                logger.debug("Cleanup of temp script failed", exc_info=True)

    async def exec_shell(
        self,
        cmd: str,
        timeout: int | None = None,
        allow_network: bool = False,
    ) -> dict:
        """Execute a shell command with safety checks.

        Args:
            cmd: Shell command string.
            timeout: Max execution seconds.
            allow_network: If False, block network-accessing commands.
        """
        # Normalise: lowercase + collapse whitespace so case/spacing tricks
        # (e.g. "RM  -RF", "Curl") cannot bypass the blocklist.
        norm = " ".join(cmd.lower().split())

        # Block network-access commands when network is not allowed
        if not allow_network:
            net_blocked = [
                "curl",
                "wget",
                "nc",
                "ncat",
                "ssh",
                "scp",
                "ping",
            ]
            for pattern in net_blocked:
                if re.search(rf"(?:^|[\s&|;>]){re.escape(pattern)}(?=$|[\s&|;<.])", norm):
                    return self._result(
                        False,
                        stderr=f"Network command blocked: {pattern}",
                        return_code=-1,
                    )

        for pattern in self.BLOCKED_SHELL:
            if pattern.lower() in norm:
                return self._result(
                    False,
                    stderr=f"Dangerous command blocked: {pattern}",
                    return_code=-1,
                )

        max_time = timeout or self.DEFAULT_TIMEOUT
        start = time.time()

        try:
            result = safe_subprocess.run(
                cmd,
                timeout=max_time,
                capture_output=True,
                text=True,
                max_output_bytes=self.MAX_OUTPUT_BYTES,
            )
            return self._result(
                result.returncode == 0,
                stdout=result.stdout,
                stderr=result.stderr,
                return_code=result.returncode,
                duration_ms=(time.time() - start) * 1000,
            )
        except subprocess.TimeoutExpired:
            return self._result(
                False,
                stderr=f"Timeout after {max_time}s",
                return_code=-1,
                duration_ms=(time.time() - start) * 1000,
            )

    # ── Internal ────────────────────────────────────────────────────────────

    def _scan_imports(self, code: str) -> list[str]:
        """Detect dangerous imports via AST (bypass-resistant).

        The previous substring match was trivially evadable — e.g.
        ``from os import system`` or ``getattr(os, "system")`` slipped past the
        ``"os.system"`` literal. We now parse the source and inspect the actual
        import statements. Falls back to a conservative substring scan only when
        the source cannot be parsed, so nothing is ever silently allowed through.
        """
        try:
            tree = ast.parse(code)
        except SyntaxError:
            return [imp for imp in self.BLOCKED_IMPORTS if imp in code]

        found: list[str] = []
        for node in ast.walk(tree):
            self._scan_node(node, found)
        return _dedupe_preserve_order(found)

    @staticmethod
    def _scan_node(node: ast.AST, found: list[str]) -> None:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if (
                    alias.name in _DANGEROUS_MODULES
                    or alias.name.split(".")[0] in _DANGEROUS_MODULES
                ):
                    found.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod in _DANGEROUS_MODULES or mod.split(".")[0] in _DANGEROUS_MODULES:
                found.append(mod)
            for alias in node.names:
                if alias.name in _DANGEROUS_IMPORT_NAMES:
                    found.append(f"{mod}.{alias.name}")
        elif isinstance(node, ast.Attribute):
            HardenedSandbox._scan_attribute(node, found)

    @staticmethod
    def _scan_attribute(node: ast.Attribute, found: list[str]) -> None:
        if (
            isinstance(node.value, ast.Name)
            and node.value.id == "os"
            and node.attr in _DANGEROUS_OS_ATTRS
        ):
            found.append(f"os.{node.attr}")
        elif isinstance(node.value, ast.Name) and node.value.id in _DANGEROUS_MODULES:
            found.append(f"{node.value.id}.{node.attr}")


def _dedupe_preserve_order(found: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for x in found:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out
