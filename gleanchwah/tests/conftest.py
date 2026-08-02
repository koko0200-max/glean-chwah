"""Shared pytest fixtures for the GleanChwah test suite.

The desktop API intentionally ships **no hardcoded default admin password** —
it is resolved at runtime from ``GLEANCHWAH_ADMIN_PASSWORD`` (env var), a
persisted token file, or auto-generation on first boot. Tests that exercise
the auth endpoints therefore configure a known password here, so the suite
never depends on a credential living in source code.

This is a *test-environment* configuration only; production behaviour is
unchanged.

Additional shared fixtures: tmp_db, mock_httpx_client, event_bus, memory.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest


@pytest.fixture(autouse=True)
def _test_admin_password(monkeypatch):
    """Provide a known admin password for the duration of every test."""
    monkeypatch.setenv("GLEANCHWAH_ADMIN_PASSWORD", "admin123")
    import desktop.server.api as _api

    # The resolver caches the first resolved value; reset it so each test
    # re-reads the env var we just set (avoids cross-test cache bleed).
    if hasattr(_api, "_admin_password_cache"):
        monkeypatch.setattr(_api, "_admin_password_cache", None)


# ── Database fixtures ────────────────────────────────────────────────────


@pytest.fixture
def tmp_db(tmp_path) -> str:
    """Return a path to a temporary SQLite database file."""
    return str(tmp_path / "test.db")


@pytest.fixture
def tmp_db_dir(tmp_path) -> Path:
    """Return a temporary directory for database files."""
    return tmp_path


# ── Mock HTTP client ─────────────────────────────────────────────────────


@pytest.fixture
def mock_httpx_client():
    """A mock httpx.AsyncClient for testing HTTP-dependent code."""
    client = AsyncMock()
    response = MagicMock()
    response.status_code = 200
    response.text = "OK"
    response.json.return_value = {}
    client.post.return_value = response
    client.get.return_value = response
    client.__aenter__.return_value = client
    client.__aexit__.return_value = False
    return client


@pytest.fixture
def mock_httpx_response():
    """A configurable mock HTTP response."""
    resp = MagicMock()
    resp.status_code = 200
    resp.text = "OK"
    resp.json.return_value = {}
    return resp


# ── Event Bus ────────────────────────────────────────────────────────────


@pytest.fixture
def event_bus():
    """Provide a fresh EventBus instance."""
    from gleanchwah.core.event_bus import EventBus

    return EventBus()


# ── Memory ───────────────────────────────────────────────────────────────


@pytest.fixture
def memory(tmp_db):
    """Provide a MemoryManager instance with a temp database."""
    from gleanchwah.core.memory import MemoryManager

    return MemoryManager(db_path=tmp_db)


# ── Agent mocks ──────────────────────────────────────────────────────────


@pytest.fixture
def mock_agent():
    """A mock UnifiedAgent for testing."""
    agent = MagicMock()
    agent.run = AsyncMock(return_value="mock response")
    agent.model_factory = MagicMock()
    agent.model_factory.embed = MagicMock(return_value=[0.1] * 384)
    return agent


@pytest.fixture
def mock_model_factory():
    """A mock ModelFactory for testing."""
    factory = MagicMock()
    factory.chat = AsyncMock(return_value="mock chat response")
    factory.embed = MagicMock(return_value=[0.1] * 384)
    return factory


# ── Skill system ─────────────────────────────────────────────────────────


@pytest.fixture
def mock_skill_registry():
    """A mock skill registry."""
    registry = MagicMock()
    registry.list.return_value = []
    registry.get.return_value = None
    return registry
