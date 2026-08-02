"""Real LLM API integration tests — require GLEANCHWAH_LLM_API_KEY env var.

These tests are **opt-in** — set GLEANCHWAH_LLM_API_KEY + GLEANCHWAH_LLM_BASE_URL to run them.
Without credentials, everything is skipped gracefully.

Report reference: v0.5.0 criticized "Mock测试过多,缺乏真实LLM API集成测试".
This file addresses that gap by providing env-guarded real-API tests.

Current coverage after this file:
  - test_phase2_e2e.py: real LLM via mock fallback chain
  - test_quality_gate.py: real LLM for quality scoring
  - test_real_llm_integration.py (this file): focused API integration
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from gleanchwah.config import _env_get

# ══════════════════════════════════════════════════════════════════════
# Guards
# ══════════════════════════════════════════════════════════════════════

_LLM_KEY = _env_get("GLEANCHWAH_LLM_API_KEY", "")
_LLM_BASE = _env_get("GLEANCHWAH_LLM_BASE_URL", "https://api.openai.com/v1")
_LLM_MODEL = _env_get("GLEANCHWAH_LLM_MODEL", "gpt-3.5-turbo")

requires_llm = pytest.mark.skipif(
    not _LLM_KEY,
    reason="Set GLEANCHWAH_LLM_API_KEY env var to enable real-LLM integration tests",
)


# ══════════════════════════════════════════════════════════════════════
# 1 — Basic connectivity
# ══════════════════════════════════════════════════════════════════════


@requires_llm
class TestLLMConnectivity:
    """Verify the LLM provider is reachable."""

    def test_simple_completion(self):
        import requests

        resp = requests.post(
            f"{_LLM_BASE}/chat/completions",
            headers={
                "Authorization": f"Bearer {_LLM_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": _LLM_MODEL,
                "messages": [{"role": "user", "content": "Say 'ok' only."}],
                "max_tokens": 5,
                "temperature": 0,
            },
            timeout=30,
        )
        assert resp.status_code == 200, f"LLM API returned {resp.status_code}: {resp.text[:200]}"
        data = resp.json()
        assert "choices" in data, f"Unexpected response: {json.dumps(data, indent=2)[:300]}"
        text = data["choices"][0]["message"]["content"].strip().lower()
        assert "ok" in text, f"Expected 'ok', got: {text}"

    def test_rate_limit_handling(self):
        """Verify we can detect rate-limit errors gracefully."""
        import requests

        # Use a deliberately tiny request — should succeed or return 429
        resp = requests.post(
            f"{_LLM_BASE}/chat/completions",
            headers={
                "Authorization": f"Bearer {_LLM_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": _LLM_MODEL,
                "messages": [{"role": "user", "content": "hi"}],
                "max_tokens": 1,
                "temperature": 0,
            },
            timeout=30,
        )
        # Either success (200) or rate-limited (429) — neither should crash
        assert resp.status_code in (200, 429), (
            f"Unexpected status {resp.status_code}: {resp.text[:200]}"
        )


# ══════════════════════════════════════════════════════════════════════
# 2 — Structured output
# ══════════════════════════════════════════════════════════════════════


@requires_llm
class TestStructuredOutput:
    """Verify the LLM can produce valid JSON."""

    def test_json_output(self):
        import requests

        resp = requests.post(
            f"{_LLM_BASE}/chat/completions",
            headers={
                "Authorization": f"Bearer {_LLM_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": _LLM_MODEL,
                "messages": [
                    {
                        "role": "system",
                        "content": "Output ONLY valid JSON with keys: status, summary. No markdown.",
                    },
                    {
                        "role": "user",
                        "content": "Analyze: The server is running at 95% CPU but no errors.",
                    },
                ],
                "max_tokens": 200,
                "temperature": 0,
            },
            timeout=30,
        )
        assert resp.status_code == 200
        data = resp.json()
        text = data["choices"][0]["message"]["content"]
        # Should be parseable JSON
        try:
            result = json.loads(text)
        except json.JSONDecodeError:
            # Some models wrap in ```json
            text = text.strip().removeprefix("```json").removesuffix("```").strip()
            result = json.loads(text)
        assert "status" in result, f"Missing 'status' in: {text[:200]}"
        assert "summary" in result, f"Missing 'summary' in: {text[:200]}"


# ══════════════════════════════════════════════════════════════════════
# 3 — Tool calling
# ══════════════════════════════════════════════════════════════════════


@requires_llm
class TestToolCalling:
    """Verify the LLM supports function-calling / tool-use."""

    def test_basic_tool_call(self):
        import requests

        tools = [
            {
                "type": "function",
                "function": {
                    "name": "get_weather",
                    "description": "Get current weather for a city",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "city": {"type": "string"},
                            "unit": {"type": "string", "enum": ["celsius", "fahrenheit"]},
                        },
                        "required": ["city"],
                    },
                },
            }
        ]

        resp = requests.post(
            f"{_LLM_BASE}/chat/completions",
            headers={
                "Authorization": f"Bearer {_LLM_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": _LLM_MODEL,
                "messages": [{"role": "user", "content": "What's the weather in Beijing?"}],
                "tools": tools,
                "tool_choice": "auto",
                "max_tokens": 50,
            },
            timeout=30,
        )
        assert resp.status_code == 200
        data = resp.json()
        msg = data["choices"][0]["message"]
        # Either a text reply or a tool_call — both valid
        assert msg.get("content") or msg.get("tool_calls"), (
            f"No content or tool_calls: {json.dumps(msg, indent=2)[:300]}"
        )


# ══════════════════════════════════════════════════════════════════════
# 4 — Streaming
# ══════════════════════════════════════════════════════════════════════


@requires_llm
class TestStreaming:
    """Verify streaming responses work end-to-end."""

    def test_streaming_chunks(self):
        import requests

        resp = requests.post(
            f"{_LLM_BASE}/chat/completions",
            headers={
                "Authorization": f"Bearer {_LLM_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": _LLM_MODEL,
                "messages": [{"role": "user", "content": "Count from 1 to 3, one per line."}],
                "stream": True,
                "max_tokens": 30,
            },
            timeout=30,
            stream=True,
        )
        assert resp.status_code == 200

        chunks: list[str] = []
        for line in resp.iter_lines(decode_unicode=True):
            if not line or not line.startswith("data: "):
                continue
            payload = line[6:]
            if payload == "[DONE]":
                break
            try:
                chunk = json.loads(payload)
                delta = chunk["choices"][0].get("delta", {}).get("content", "")
                if delta:
                    chunks.append(delta)
            except (json.JSONDecodeError, KeyError, IndexError):
                continue

        assert len(chunks) > 0, "No streaming chunks received"
        combined = "".join(chunks)
        assert any(c in combined for c in ("1", "2", "3")), f"No count found in: {combined}"
