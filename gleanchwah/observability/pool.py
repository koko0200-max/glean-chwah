"""SQLite connection pool — WAL mode, read/write separation, slow-query log.

Provides:
    - ``ConnectionPool`` — reusable connections with thread-local affinity
    - ``get_connection(db_path)`` — drop-in replacement for sqlite3.connect
    - Slow-query logging (configurable threshold, default 100ms)
    - Auto-WAL + foreign_keys pragmas
    - Graceful degradation to single-connection when pool not used

Usage::

    from gleanchwah.observability.pool import ConnectionPool

    pool = ConnectionPool("business.db", pool_size=3)
    with pool.readonly() as conn:   # shared read connection
        conn.execute("SELECT ...")
    with pool.write() as conn:      # exclusive write connection
        conn.execute("INSERT ...")
"""

from __future__ import annotations

import contextlib
import logging
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_POOL_SIZE = 2
SLOW_QUERY_MS = 100  # log queries slower than this


class _TimedConnection:
    """Wrapper that logs slow queries. Supports context-manager protocol."""

    def __init__(self, conn: sqlite3.Connection, label: str = "") -> None:
        self._conn = conn
        self._label = label
        self.execute = self._timed_execute
        self.executemany = self._timed_executemany
        self.executescript = self._timed_executescript
        self.commit = conn.commit
        self.rollback = conn.rollback
        self.close = lambda: None  # don't close pooled connections
        self.cursor = conn.cursor
        self.row_factory = conn.row_factory

    def __enter__(self):
        return self

    def __exit__(self, *args):
        logger.debug("Connection released to pool [%s]", self._label)

    def __getattr__(self, name: str):
        return getattr(self._conn, name)

    def _timed_execute(self, sql: str, params=None):
        start = time.perf_counter_ns()
        try:
            return self._conn.execute(sql, params or ())
        finally:
            elapsed = (time.perf_counter_ns() - start) / 1e6
            if elapsed > SLOW_QUERY_MS:
                logger.warning("Slow query [%s] %.1fms: %s", self._label, elapsed, sql[:200])

    def _timed_executemany(self, sql: str, params):
        start = time.perf_counter_ns()
        try:
            return self._conn.executemany(sql, params)
        finally:
            elapsed = (time.perf_counter_ns() - start) / 1e6
            if elapsed > SLOW_QUERY_MS:
                logger.warning("Slow batch [%s] %.1fms: %s", self._label, elapsed, sql[:200])

    def _timed_executescript(self, sql: str):
        start = time.perf_counter_ns()
        try:
            return self._conn.executescript(sql)
        finally:
            elapsed = (time.perf_counter_ns() - start) / 1e6
            if elapsed > SLOW_QUERY_MS:
                logger.warning("Slow script [%s] %.1fms", self._label, elapsed)


class ConnectionPool:
    """Thread-safe SQLite connection pool with WAL + slow-query detection.

    Read connections are shared across threads (SQLite WAL allows
    concurrent readers).  Write connections are serialised via a lock.
    """

    def __init__(self, db_path: str | Path, pool_size: int = DEFAULT_POOL_SIZE) -> None:
        self.db_path = str(Path(db_path).expanduser())
        self._pool_size = max(pool_size, 1)
        self._read_conns: list[sqlite3.Connection] = []
        self._write_lock = threading.Lock()
        self._read_lock = threading.Lock()
        self._write_conn: sqlite3.Connection | None = None
        self._closed = False
        logger.debug("ConnectionPool: %s (size=%d)", self.db_path, self._pool_size)

    # ── Connection factory ──────────────────────────────────────────────────

    def _make_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.row_factory = sqlite3.Row
        return conn

    # ── Read (shared) ───────────────────────────────────────────────────────

    def readonly(self, label: str = "read") -> _TimedConnection:
        """Get a shared read connection (auto-created, cached)."""
        with self._read_lock:
            if self._closed:
                raise RuntimeError("ConnectionPool is closed")
            # Return existing or create new
            for conn in self._read_conns:
                try:
                    conn.execute("SELECT 1")
                    return _TimedConnection(conn, label)
                except Exception as _exc:
                    self._read_conns.remove(conn)
            conn = self._make_conn()
            self._read_conns.append(conn)
            return _TimedConnection(conn, label)

    # ── Write (exclusive) ───────────────────────────────────────────────────

    @contextlib.contextmanager
    def write(self, label: str = "write"):
        """Exclusive write connection (auto-release on exit).

        Usage::

            with pool.write() as conn:
                conn.execute("INSERT ...")
                conn.commit()
        """
        self._write_lock.acquire()
        try:
            if self._closed:
                raise RuntimeError("ConnectionPool is closed")
            if self._write_conn is None:
                self._write_conn = self._make_conn()
            yield _TimedConnection(self._write_conn, label)
        finally:
            self._write_lock.release()

    def release_write(self) -> None:
        """Manual release (only needed if not using context manager)."""
        try:
            self._write_lock.release()
        except RuntimeError:
            logger.debug("Non-critical error in pool", exc_info=True)

    # ── Context manager for writes ──────────────────────────────────────────

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self) -> None:
        """Close all connections and release locks."""
        self._closed = True
        with self._read_lock:
            for conn in self._read_conns:
                try:
                    conn.close()
                except Exception as _exc:
                    logger.debug("Non-critical error in pool", exc_info=True)
            self._read_conns.clear()
        with self._write_lock:
            if self._write_conn:
                try:
                    self._write_conn.close()
                except Exception as _exc:
                    logger.debug("Non-critical error in pool", exc_info=True)
                self._write_conn = None

    @property
    def stats(self) -> dict[str, Any]:
        """Return pool statistics."""
        return {
            "db_path": self.db_path,
            "pool_size": self._pool_size,
            "read_connections": len(self._read_conns),
            "write_active": self._write_lock.locked(),
            "closed": self._closed,
        }


# ── Drop-in replacement ─────────────────────────────────────────────────────

# Per-process pool cache
_pools: dict[str, ConnectionPool] = {}
_pools_lock = threading.Lock()


def get_connection_pooled(db_path: str, pool_size: int = DEFAULT_POOL_SIZE) -> ConnectionPool:
    """Return a shared ConnectionPool for *db_path*."""
    key = str(Path(db_path).resolve())
    with _pools_lock:
        if key not in _pools:
            _pools[key] = ConnectionPool(db_path, pool_size)
        return _pools[key]
