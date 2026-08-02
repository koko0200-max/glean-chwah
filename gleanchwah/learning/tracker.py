"""Tracker — records structured execution traces for the learning loop."""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from gleanchwah.types import ExecutionTrace, ToolCall

logger = logging.getLogger(__name__)

# Default DB path relative to package root
DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "learning.db"


class Tracker:
    """Records and retrieves structured execution traces stored in SQLite.

    The Tracker persists every agent interaction trace so the learning loop
    can later evaluate, reflect on, and crystallize reusable skill patterns.
    """

    def __init__(self, db_path: str | Path | None = None) -> None:
        """Initialize the tracker with a SQLite database path.

        Args:
            db_path: Path to the SQLite database file. Defaults to
                ``<package_root>/data/learning.db``.
        """
        self._db_path = Path(db_path or DEFAULT_DB_PATH)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None
        self._lock = threading.RLock()  # re-entrant so self.conn works inside locked methods
        self._init_db()

    # ── Connection management ──────────────────────────────────────────

    @property
    def conn(self) -> sqlite3.Connection:
        """Return the active SQLite connection (lazy-open + thread-safe)."""
        with self._lock:
            if self._conn is None:
                self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
                self._conn.row_factory = sqlite3.Row
            return self._conn

    def close(self) -> None:
        """Close the database connection if open."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    # ── Schema ─────────────────────────────────────────────────────────

    def _init_db(self) -> None:
        """Create the ``learning_traces`` table if it does not exist."""
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS learning_traces (
                trace_id     TEXT PRIMARY KEY,
                query        TEXT NOT NULL,
                plan         TEXT NOT NULL,       -- JSON-encoded list
                tool_calls   TEXT NOT NULL,       -- JSON-encoded list
                response     TEXT,
                start_time   TEXT NOT NULL,       -- ISO-8601
                end_time     TEXT,
                success      INTEGER NOT NULL DEFAULT 1,
                error        TEXT,
                tokens_used  INTEGER NOT NULL DEFAULT 0,
                model        TEXT NOT NULL DEFAULT ''
            )
            """,
        )
        self.conn.commit()

    # ── CRUD ───────────────────────────────────────────────────────────

    def record(self, trace: ExecutionTrace) -> str:
        """Persist an execution trace and return its unique trace ID.

        Args:
            trace: The ``ExecutionTrace`` to store.

        Returns:
            A UUID4 string identifying this trace.
        """
        trace_id = uuid.uuid4().hex
        trace.trace_id = trace_id

        with self._lock:
            self.conn.execute(
                """
                INSERT INTO learning_traces
                    (trace_id, query, plan, tool_calls, response,
                     start_time, end_time, success, error, tokens_used, model)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trace_id,
                    trace.query,
                    json.dumps(trace.plan, default=str),
                    json.dumps(
                        [self._tool_call_to_dict(tc) for tc in trace.tool_calls],
                        default=str,
                    ),
                    trace.response,
                    trace.start_time.isoformat(),
                    trace.end_time.isoformat() if trace.end_time else None,
                    int(trace.success),
                    trace.error,
                    trace.tokens_used,
                    trace.model,
                ),
            )
            self.conn.commit()
        logger.debug("Recorded trace %s (query=%.60s…)", trace_id, trace.query)
        return trace_id

    def get(self, trace_id: str) -> ExecutionTrace | None:
        """Retrieve a single trace by its ID.

        Args:
            trace_id: The trace identifier returned by :meth:`record`.

        Returns:
            The deserialized ``ExecutionTrace``, or ``None`` if not found.
        """
        row = self.conn.execute(
            "SELECT * FROM learning_traces WHERE trace_id = ?",
            (trace_id,),
        ).fetchone()
        if row is None:
            return None
        return self._row_to_trace(row)

    def list_recent(self, limit: int = 50) -> list[ExecutionTrace]:
        """Return the most recent traces, ordered by start time descending.

        Args:
            limit: Maximum number of traces to return (default 50).

        Returns:
            A list of ``ExecutionTrace`` objects.
        """
        rows = self.conn.execute(
            "SELECT * FROM learning_traces ORDER BY start_time DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [self._row_to_trace(r) for r in rows]

    # ── Signal extraction ──────────────────────────────────────────────

    def extract_signal(self, trace: ExecutionTrace) -> dict[str, Any]:
        """Compute lightweight heuristic features from a trace.

        These features are used by the :class:`Evaluator` to decide whether
        a trace is worth learning from.

        Args:
            trace: The execution trace to analyse.

        Returns:
            A dictionary with the following keys:

            - **complexity_score** — number of unique tools used.
            - **novelty_score** — heuristic based on tool-chain length > 2.
            - **tool_chain_length** — total tool calls in the trace.
            - **error_patterns** — list of distinct error messages.
            - **repetition_pattern** — ``True`` if the same tool was called
              more than once with different arguments.
        """
        tool_names = [tc.name for tc in trace.tool_calls]
        unique_tools = set(tool_names)
        errors = [tc.error for tc in trace.tool_calls if tc.error]

        return {
            "complexity_score": len(unique_tools),
            "novelty_score": 0.3 if len(tool_names) > 2 else 0.0,
            "tool_chain_length": len(trace.tool_calls),
            "error_patterns": errors,
            "repetition_pattern": len(tool_names) != len(unique_tools),
        }

    # ── Internal helpers ───────────────────────────────────────────────

    @staticmethod
    def _tool_call_to_dict(tc: ToolCall) -> dict[str, Any]:
        """Serialize a ``ToolCall`` to a JSON-compatible dict."""
        return {
            "id": tc.id,
            "name": tc.name,
            "arguments": tc.arguments,
            "result": tc.result,
            "duration_ms": tc.duration_ms,
            "error": tc.error,
        }

    @staticmethod
    def _row_to_trace(row: sqlite3.Row) -> ExecutionTrace:
        """Deserialize a database row into an ``ExecutionTrace``."""
        plan: list[dict[str, Any]] = json.loads(row["plan"])
        tool_calls_data: list[dict[str, Any]] = json.loads(row["tool_calls"])

        tool_calls = [
            ToolCall(
                id=tc["id"],
                name=tc["name"],
                arguments=tc.get("arguments", {}),
                result=tc.get("result"),
                duration_ms=tc.get("duration_ms"),
                error=tc.get("error"),
            )
            for tc in tool_calls_data
        ]

        return ExecutionTrace(
            query=row["query"],
            plan=plan,
            tool_calls=tool_calls,
            response=row["response"],
            trace_id=row["trace_id"],
            start_time=datetime.fromisoformat(row["start_time"]),
            end_time=datetime.fromisoformat(row["end_time"]) if row["end_time"] else None,
            success=bool(row["success"]),
            error=row["error"],
            tokens_used=row["tokens_used"],
            model=row["model"],
        )
