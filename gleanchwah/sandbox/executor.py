"""SandboxExecutor - isolated subprocess execution.

Delegates all execution to ``gleanchwah.security.safe_subprocess`` to avoid
maintaining two parallel subprocess implementations (§5.5 shell-free policy).
"""

import os
import sys
import tempfile

from gleanchwah.security import safe_subprocess


class SandboxError(Exception):
    """Raised when sandboxed execution fails."""


class SandboxExecutor:
    """Execute code in isolated subprocess with resource limits.

    All subprocess calls are delegated to ``safe_subprocess.run()``, which
    enforces the shell-free execution policy (§5.5) and provides output
    truncation, timeout handling, and seccomp hardening on Linux.
    """

    TIMEOUT = 30
    MAX_OUTPUT = 1024 * 100  # 100KB

    async def exec_python(self, code: str, timeout: int | None = None) -> dict:
        max_time = timeout or self.TIMEOUT
        # Write code to temp file and close it BEFORE running subprocess,
        # so the file handle is released (Windows cannot delete open files).
        fd, tmp_path = tempfile.mkstemp(suffix=".py")
        try:
            with os.fdopen(fd, "w") as f:
                f.write(code)
                f.flush()
            try:
                result = safe_subprocess.run(
                    [sys.executable, "-u", tmp_path],
                    timeout=max_time,
                    capture_output=True,
                    text=True,
                    max_output_bytes=self.MAX_OUTPUT,
                    env={**os.environ, "PYTHONPATH": "", "PYTHONSTARTUP": ""},
                )
                return {
                    "success": result.returncode == 0,
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                    "return_code": result.returncode,
                }
            except Exception as exc:
                import subprocess

                if isinstance(exc, subprocess.TimeoutExpired):
                    return {
                        "success": False,
                        "stdout": "",
                        "stderr": f"Timeout after {max_time}s",
                        "return_code": -1,
                    }
                raise
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass  # File may still be locked on Windows; best-effort cleanup

    async def exec_shell(self, cmd: str, timeout: int | None = None) -> dict:
        blocked = ["rm -rf /", "dd if=", ":(){ :|:& };:", "> /dev/sda", "mkfs.", "format"]
        if any(b.lower() in cmd.lower() for b in blocked):
            return {
                "success": False,
                "stdout": "",
                "stderr": "Command blocked for safety",
                "return_code": -1,
            }
        max_time = timeout or self.TIMEOUT
        try:
            # §5.5: shell-free execution. A string command is split with shlex
            # inside safe_subprocess (no shell spawned) — eliminates injection.
            result = safe_subprocess.run(
                cmd,
                timeout=max_time,
                capture_output=True,
                text=True,
                max_output_bytes=self.MAX_OUTPUT,
            )
            return {
                "success": result.returncode == 0,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "return_code": result.returncode,
            }
        except Exception as exc:
            import subprocess

            if isinstance(exc, subprocess.TimeoutExpired):
                return {
                    "success": False,
                    "stdout": "",
                    "stderr": f"Timeout after {max_time}s",
                    "return_code": -1,
                }
            raise
