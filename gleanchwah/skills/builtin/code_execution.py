"""code_execution - Execute code (Python/JS/Shell) in subprocess sandbox."""

from __future__ import annotations

import ast
import logging
import subprocess
import sys
import tempfile

logger = logging.getLogger(__name__)
from pathlib import Path  # noqa: E402
from typing import Any, cast  # noqa: E402

from gleanchwah.security import safe_subprocess  # noqa: E402

skill_meta = {
    "name": "code_execution",
    "description": "Execute Python, JavaScript, or shell code in a subprocess sandbox",
    "category": "developer",
    "version": "1.0.0",
}


async def execute(args: dict, context: dict) -> str:
    """Execute code in a sandboxed subprocess.

    Args:
      - language (str): "python", "python3", "js", "node", "shell", "bash", "sh"
      - code (str): Source code to execute
      - timeout (int): Max execution time in seconds (default 30)
      - args (list): Command-line arguments to pass to the script
    """
    language = args.get("language", "python")
    code = args.get("code", "")
    timeout = int(args.get("timeout", 30))
    script_args = cast(list[str], args.get("args", []))
    logger = context.get("logger")

    if not code:
        return "❌ No code provided."

    if logger:
        logger.debug("code_execution: language=%s timeout=%d", language, timeout)

    # Security: block dangerous patterns
    if language in ("python", "python3"):
        safety = _check_python_safety(code)
        if safety:
            return f"❌ Blocked: {safety}"

    try:
        if language in ("python", "python3"):
            return _exec_python(code, timeout, script_args, logger)
        elif language in ("js", "node", "javascript"):
            return _exec_javascript(code, timeout, script_args, logger)
        elif language in ("shell", "bash", "sh"):
            return _exec_shell(code, timeout, logger)
        else:
            return f"❌ Unsupported language: {language}"
    except subprocess.TimeoutExpired:
        return f"❌ Execution timed out after {timeout}s"
    except Exception as e:
        return f"❌ Execution error: {e}"


def _check_python_safety(code: str) -> str | None:
    """Check Python code for dangerous patterns. Returns reason or None."""
    dangerous_imports = [
        "shutil.rmtree",
        "os.remove",
        "os.unlink",
        "os.rmdir",
        "os.system",
        "subprocess",
        "os.popen",
        "os.exec",
        "sys.exit",
        "os._exit",
    ]
    try:
        tree = ast.parse(code)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Attribute):
                    full = (
                        f"{node.func.value.id}.{node.func.attr}"
                        if isinstance(node.func.value, ast.Name)
                        else ""
                    )
                    for dangerous in dangerous_imports:
                        if dangerous in full:
                            return f"Dangerous call detected: {full}"
                elif isinstance(node.func, ast.Name):
                    if node.func.id in ("eval", "exec", "__import__"):
                        return f"Dangerous function: {node.func.id}()"
    except SyntaxError:
        logger.debug("AST visitor hit syntax error in code block", exc_info=True)
    return None


def _exec_python(code: str, timeout: int, script_args: list, logger: Any) -> str:
    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".py",
        prefix="gleanchwah_",
        delete=False,
        encoding="utf-8",
    ) as f:
        f.write(code)
        f.flush()
        tmp_path = f.name

    try:
        cmd = [sys.executable, tmp_path] + script_args
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=Path(tmp_path).parent,
        )
        output = []
        if result.stdout:
            output.append(result.stdout.rstrip())
        if result.stderr:
            output.append(f"--- stderr ---\n{result.stderr.rstrip()}")
        if result.returncode != 0:
            output.insert(0, f"⚠️ Exit code: {result.returncode}")

        if not output:
            return "✅ Code executed successfully (no output)."
        return "\n".join(output)
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def _exec_javascript(code: str, timeout: int, script_args: list[str], logger: Any) -> str:
    # Try node first
    node_paths = ["node", "nodejs"]
    node_cmd = None
    for cmd in node_paths:
        try:
            subprocess.run([cmd, "--version"], capture_output=True, timeout=5)
            node_cmd = cmd
            break
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue

    if not node_cmd:
        return "❌ Node.js not found in PATH. Install Node.js to execute JavaScript."

    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".js",
        prefix="gleanchwah_",
        delete=False,
        encoding="utf-8",
    ) as f:
        f.write(code)
        f.flush()
        tmp_path = f.name

    try:
        run_cmd = [node_cmd, tmp_path] + script_args
        result = subprocess.run(
            run_cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        output = []
        if result.stdout:
            output.append(result.stdout.rstrip())
        if result.stderr:
            output.append(f"--- stderr ---\n{result.stderr.rstrip()}")
        if result.returncode != 0:
            output.insert(0, f"⚠️ Exit code: {result.returncode}")

        if not output:
            return "✅ Code executed successfully (no output)."
        return "\n".join(output)
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def _exec_shell(code: str, timeout: int, logger: Any) -> str:
    # Only allow safe commands by default
    safe_prefixes = [
        "echo",
        "ls",
        "cat",
        "head",
        "tail",
        "wc",
        "sort",
        "uniq",
        "grep",
        "find",
        "date",
        "whoami",
        "pwd",
        "env",
        "which",
        "python",
        "python3",
        "node",
        "npm",
        "pip",
        "pip3",
        "git",
        "curl",
        "wget",
        "df",
        "du",
        "ps",
        "top",
        "free",
        "uname",
        "id",
        "stat",
        "file",
        "tree",
    ]

    first_word = code.strip().split()[0] if code.strip() else ""
    if first_word and first_word not in safe_prefixes:
        return f"❌ Command '{first_word}' is not in the allowed list for shell execution."

    # §5.5: shell-free execution. The allowlist above still gates which command
    # may run; safe_subprocess then shlex-splits `code` and runs it WITHOUT a
    # shell, so shell metacharacters can never be reinterpreted.
    result = safe_subprocess.run(
        code,
        timeout=timeout,
        capture_output=True,
        text=True,
    )
    output = []
    if result.stdout:
        output.append(result.stdout.rstrip())
    if result.stderr:
        output.append(f"--- stderr ---\n{result.stderr.rstrip()}")
    if result.returncode != 0:
        output.insert(0, f"⚠️ Exit code: {result.returncode}")

    if not output:
        return "✅ Command executed successfully (no output)."
    return "\n".join(output[:200])
