"""Hardened subprocess execution — shell-free by construction (roadmap §5.5).

Replaces the legacy ``shell=True`` execution paths.  Spawning a shell is
the root cause of command-injection; by never invoking a shell we eliminate
that entire class of vulnerability.

On Linux, when the optional ``seccomp`` package is installed
(``gleanchwah[security]``), child processes are additionally confined with
a syscall denylist.  This is best-effort: when the dependency is absent
(e.g. on Windows, or a minimal install) we degrade gracefully to plain
``shell=False`` execution — still safe, just without the extra syscall fence.

.. warning::

   When seccomp is unavailable or fails to apply, a ``WARNING`` is logged.
   In production deployments that process untrusted input, ensure the
   ``seccomp`` package is installed on Linux hosts.  On Windows/macOS the
   syscall filter is not available; rely on the shell-free execution model
   and consider additional OS-level isolation (containers, job objects).
"""

from __future__ import annotations

import logging
import shlex
import subprocess
import sys
from collections.abc import Sequence
from typing import Union

logger = logging.getLogger(__name__)

Command = Union[str, Sequence[str]]  # noqa: UP007


class UnsafeShellError(ValueError):
    """Raised when a caller attempts to enable ``shell=True``."""


def _linux_seccomp_preexec() -> object | None:
    """Return a POSIX ``preexec_fn`` that applies a seccomp denylist, or None.

    Active only on Linux with the optional ``seccomp`` package present.
    Logs a ``WARNING`` (not DEBUG) when seccomp is unavailable or fails,
    so that operators running in production can detect missing isolation.
    """
    if sys.platform != "linux":
        logger.warning(
            "seccomp not available on %s — subprocess running without "
            "syscall filter (shell-free execution still active)",
            sys.platform,
        )
        return None
    try:
        import seccomp
    except Exception as _exc:
        logger.warning(
            "seccomp optional dep not installed — subprocess running without "
            "syscall filter. Install with: pip install gleanchwah[security] "
            "(Linux only). Shell-free execution is still active.",
        )
        return None

    def _apply() -> None:
        try:
            flt = seccomp.SyscallFilter(seccomp.ALLOW)
            for sc in (
                "mount",
                "umount2",
                "ptrace",
                "kexec_load",
                "reboot",
                "swapon",
                "swapoff",
                "init_module",
                "finit_module",
                "bpf",
                "settimeofday",
                "acct",
                "lookup_dcookie",
                "perf_event_open",
                "fanotify_init",
                "name_to_handle_at",
            ):
                try:
                    flt.add_rule(seccomp.KILL, sc)
                except Exception as _exc:
                    pass
            flt.load()
            logger.debug("seccomp syscall filter applied successfully")
        except Exception as _exc:
            logger.warning(
                "seccomp apply failed — subprocess running WITHOUT syscall "
                "filter. Shell-free execution is still active but the extra "
                "isolation layer is missing.",
                exc_info=True,
            )

    return _apply


def run(
    cmd: Command,
    *,
    timeout: float | None = None,
    capture_output: bool = True,
    text: bool = True,
    check: bool = False,
    env: dict | None = None,
    cwd: str | None = None,
    max_output_bytes: int | None = None,
    **kwargs,
) -> subprocess.CompletedProcess:
    """Shell-free subprocess runner.

    ``shell=True`` is NEVER accepted — this module exists precisely to
    eliminate shell injection.  If you need shell-like string splitting,
    pass a string to ``cmd`` and it will be ``shlex.split()`` into an argv
    list.

    Args:
        cmd: argv list (preferred) or a string (split with ``shlex``).

    Returns:
        ``subprocess.CompletedProcess`` (stdout/stderr truncated to
        ``max_output_bytes`` when provided).
    """
    argv = shlex.split(cmd) if isinstance(cmd, str) else list(cmd)
    if not argv:
        raise ValueError("refusing to execute an empty command")

    if kwargs.pop("shell", False):
        raise UnsafeShellError(
            "shell=True is forbidden — pass a string to cmd for shlex.split() instead"
        )

    preexec_fn = None
    if sys.platform == "linux" and env is None:
        preexec_fn = _linux_seccomp_preexec()

    try:
        result = subprocess.run(
            argv,
            shell=False,
            timeout=timeout,
            capture_output=capture_output,
            text=text,
            check=check,
            env=env,
            cwd=cwd,
            preexec_fn=preexec_fn,
            **kwargs,
        )
    except TypeError:
        logger.warning(
            "preexec_fn not supported in this environment — retrying "
            "without seccomp (shell-free execution still active)",
        )
        result = subprocess.run(
            argv,
            shell=False,
            timeout=timeout,
            capture_output=capture_output,
            text=text,
            check=check,
            env=env,
            cwd=cwd,
            **kwargs,
        )

    if max_output_bytes:
        if result.stdout:
            result.stdout = result.stdout[-max_output_bytes:]
        if result.stderr:
            result.stderr = result.stderr[-max_output_bytes:]

    return result


def exec_shell(
    cmd: str,
    *,
    timeout: float | None = None,
    max_output_bytes: int = 100 * 1024,
    **kwargs,
) -> subprocess.CompletedProcess:
    """Back-compat helper for legacy callers that passed a shell *string*.

    The string is split with ``shlex`` and executed without a shell,
    removing the injection vector while preserving the previous call
    signature.
    """
    return run(
        cmd,
        timeout=timeout,
        max_output_bytes=max_output_bytes,
        **kwargs,
    )
