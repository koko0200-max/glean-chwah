"""scheduled_tasks - Create, list, and delete cron-like scheduled tasks stored in SQLite."""

from __future__ import annotations

import json
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

skill_meta = {
    "name": "scheduled_tasks",
    "description": "Create, list, and delete cron-like scheduled tasks",
    "category": "system",
    "version": "1.0.0",
}

DB_DIR = Path.home() / ".gleanchwah"
DB_PATH = DB_DIR / "scheduled_tasks.db"


def _get_db() -> sqlite3.Connection:
    DB_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS scheduled_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            cron_expression TEXT NOT NULL,
            command TEXT NOT NULL,
            enabled INTEGER DEFAULT 1,
            created_at TEXT DEFAULT (datetime('now')),
            last_run TEXT,
            next_run TEXT,
            metadata TEXT
        )
    """)
    conn.commit()
    return conn


# ── Action handlers ────────────────────────────────────────────────────────


def _do_create(conn: sqlite3.Connection, args: dict) -> str:
    name = args.get("name", "")
    cron = args.get("cron", "")
    command = args.get("command", "")
    if not all([name, cron, command]):
        return "❌ name, cron, and command are required."
    if not _validate_cron(cron):
        return f"❌ Invalid cron expression: {cron}"
    metadata = args.get("metadata", {})
    conn.execute(
        "INSERT INTO scheduled_tasks (name, cron_expression, command, metadata) "
        "VALUES (?, ?, ?, ?)",
        (name, cron, command, json.dumps(metadata)),
    )
    conn.commit()
    return f"✅ Task '{name}' created with cron '{cron}'"


def _do_list(conn: sqlite3.Connection) -> str:
    cursor = conn.execute(
        "SELECT * FROM scheduled_tasks ORDER BY created_at DESC",
    )
    tasks = cursor.fetchall()
    if not tasks:
        return "📋 No scheduled tasks."
    lines = ["📋 Scheduled Tasks:"]
    for t in tasks:
        status = "✅" if t["enabled"] else "⏸️"
        lines.append(
            f"\n{status} #{t['id']} **{t['name']}**\n"
            f"   Cron: `{t['cron_expression']}`\n"
            f"   Command: `{t['command']}`\n"
            f"   Created: {t['created_at']}\n"
            f"   Last run: {t['last_run'] or 'never'}",
        )
    return "\n".join(lines)


def _do_delete(conn: sqlite3.Connection, args: dict) -> str:
    task_id = args.get("task_id")
    name = args.get("name", "")
    if task_id:
        conn.execute("DELETE FROM scheduled_tasks WHERE id = ?", (task_id,))
    elif name:
        conn.execute("DELETE FROM scheduled_tasks WHERE name = ?", (name,))
    else:
        return "❌ Provide task_id or name."
    conn.commit()
    return "✅ Task deleted"


def _do_toggle(conn: sqlite3.Connection, args: dict, enabled: bool) -> str:
    task_id = args.get("task_id")
    name = args.get("name", "")
    val = 1 if enabled else 0
    if task_id:
        conn.execute(
            "UPDATE scheduled_tasks SET enabled = ? WHERE id = ?",
            (val, task_id),
        )
    elif name:
        conn.execute(
            "UPDATE scheduled_tasks SET enabled = ? WHERE name = ?",
            (val, name),
        )
    else:
        return "❌ Provide task_id or name."
    conn.commit()
    return f"✅ Task {'enabled' if enabled else 'disabled'}"


def _resolve_task(conn: sqlite3.Connection, args: dict):
    task_id = args.get("task_id")
    name = args.get("name", "")
    if task_id:
        cursor = conn.execute(
            "SELECT * FROM scheduled_tasks WHERE id = ?",
            (task_id,),
        )
    elif name:
        cursor = conn.execute(
            "SELECT * FROM scheduled_tasks WHERE name = ?",
            (name,),
        )
    else:
        return None
    return cursor.fetchone()


def _do_run_now(conn: sqlite3.Connection, args: dict) -> str:
    task = _resolve_task(conn, args)
    if task is None:
        return "❌ Provide task_id or name."
    if not task:
        return "❌ Task not found."
    try:
        # Use shlex.split for safer command execution (avoid shell=True)
        import shlex

        cmd_parts = shlex.split(task["command"])
        result = subprocess.run(
            cmd_parts,
            shell=False,
            capture_output=True,
            text=True,
            timeout=60,
        )
        output = result.stdout[:2000] if result.stdout else ""
        if result.stderr:
            output += f"\n(stderr: {result.stderr[:500]})"
        now = datetime.now().isoformat()
        conn.execute(
            "UPDATE scheduled_tasks SET last_run = ? WHERE id = ?",
            (now, task["id"]),
        )
        conn.commit()
        return (
            f"✅ Task #{task['id']} '{task['name']}' "
            f"executed (exit={result.returncode}):\n{output[:2500]}"
        )
    except subprocess.TimeoutExpired:
        return "❌ Task timed out after 60s"
    except Exception as e:
        return f"❌ Task execution error: {e}"


# ── Dispatch table ─────────────────────────────────────────────────────────

_ACTIONS: dict[str, Any] = {
    "create": _do_create,
    "list": lambda conn, args: _do_list(conn),
    "delete": _do_delete,
    "enable": lambda conn, args: _do_toggle(conn, args, enabled=True),
    "disable": lambda conn, args: _do_toggle(conn, args, enabled=False),
    "run_now": _do_run_now,
}


# ── Main entry point ───────────────────────────────────────────────────────


async def execute(args: dict, context: dict) -> str:
    """Manage scheduled tasks.

    Actions:
      - create: Create a new scheduled task
      - list: List all tasks
      - delete: Delete a task by ID or name
      - enable/disable: Toggle a task
      - run_now: Execute a task immediately
    """
    action = args.get("action", "list")
    logger = context.get("logger")
    if logger:
        logger.debug("scheduled_tasks: action=%s", action)

    handler = _ACTIONS.get(action)
    if handler is None:
        return f"❌ Unknown action '{action}'"

    try:
        conn = _get_db()
        return handler(conn, args)
    except Exception as e:
        return f"❌ scheduled_tasks error: {e}"
    finally:
        conn.close()


def _validate_cron(expr: str) -> bool:
    """Basic cron expression validation."""
    parts = expr.strip().split()
    if len(parts) != 5:
        return False
    for part in parts:
        if not part or len(part) > 20:
            return False
        valid_chars = set("0123456789,-*/")
        if any(c not in valid_chars for c in part):
            return False
    return True
