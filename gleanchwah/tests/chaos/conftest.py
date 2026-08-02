"""Chaos test fixtures for GleanChwah resilience testing.

Inject environmental failures and unstable LLM responses to
stress-test core error handling, retries, and backpressure.
"""

import os
import random
from unittest.mock import AsyncMock, patch

import pytest

from gleanchwah.config import _env_get


@pytest.fixture
def chaos_env():
    """Inject chaos environment: simulate disk-full on temp dirs."""
    os.environ["GLEANCHWAH_CHAOS_MODE"] = "1"
    # Simulate /tmp unwritable (PiP virtual desktop)
    with patch("tempfile.mkdtemp", side_effect=OSError("No space left on device")):
        yield
    os.environ.pop("GLEANCHWAH_CHAOS_MODE", None)


def test_chaos_env_fallback(monkeypatch):
    monkeypatch.delenv("GLEANCHWAH_CHAOS_MODE", raising=False)
    monkeypatch.setenv("CHAOS_MODE", "1")
    assert _env_get("GLEANCHWAH_CHAOS_MODE", "") == "1"


@pytest.fixture
def mock_llm_unstable():
    """Simulate LLM returning malformed or empty responses."""

    async def _chaos_response(*args, **kwargs):
        r = random.random()
        if r < 0.3:
            return ""  # empty response
        elif r < 0.6:
            return "```json\n{invalid_json"  # truncated JSON
        elif r < 0.8:
            raise TimeoutError("LLM timeout")
        else:
            return "Normal response but truncated mid-"

    return _chaos_response


@pytest.fixture
def mock_llm_chaos_model():
    """Return a ModelFactory-like object that delegates to mock_llm_unstable."""
    factory = AsyncMock()
    factory.chat = AsyncMock(side_effect=TimeoutError("LLM timeout"))
    factory.chat_stream = AsyncMock(side_effect=TimeoutError("LLM stream timeout"))
    factory.last_usage = {}
    return factory


@pytest.fixture
def temp_db():
    """Create a temporary SQLite DB for stress-tests."""
    import sqlite3

    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE IF NOT EXISTS documents (id INTEGER PRIMARY KEY, content TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS docs_fts (content)")
    conn.commit()
    yield conn
    conn.close()
