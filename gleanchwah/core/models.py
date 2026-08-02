"""ModelFactory — unified LLM abstraction layer.

Provides async chat and embedding methods across multiple providers:
DeepSeek, OpenAI, Ollama, and a mock provider for testing.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from typing import Any

import httpx

from gleanchwah.core.providers import build_base_url_map

logger = logging.getLogger(__name__)

# ── Constants ──────────────────────────────────────────────────────────────


def _build_default_base_urls() -> dict[str, str]:
    """构建 ModelFactory 默认 base_urls（从 providers 单源派生）。

    P1 修复：消除双源真相 (providers.py + models.py)。
    ModelFactory 要求 base_url 形如 ``http://host/v1``（OpenAI 兼容），
    而 providers.py 仅存根 URL（如 ``http://localhost:11434``），
    故对 ollama 自动追加 ``/v1``。
    """
    urls = build_base_url_map()
    # ollama 默认 base_url 不带 /v1，ModelFactory 需要
    if urls.get("ollama") and not urls["ollama"].endswith("/v1"):
        urls["ollama"] = urls["ollama"] + "/v1"
    return urls


DEFAULT_BASE_URLS: dict[str, str] = _build_default_base_urls()

DEFAULT_TIMEOUT = 60.0
MAX_RETRIES = 3

# ── Exceptions ─────────────────────────────────────────────────────────────


class ModelError(Exception):
    """Raised when an LLM call fails after all retries."""


class ProviderUnavailableError(ModelError):
    """Raised when a provider is not configured or unreachable."""


# ── ModelFactory ───────────────────────────────────────────────────────────


@dataclass
class ModelFactory:
    """Factory for creating and calling LLM models across providers.

    Typical usage::

        factory = ModelFactory(api_keys={"deepseek": "sk-..."})
        reply = await factory.chat("deepseek", "deepseek-chat", [
            {"role": "user", "content": "Hello"}
        ])

    Connection pooling:
        A persistent ``httpx.AsyncClient`` is lazily created on first use
        and reused across all subsequent ``chat``, ``chat_stream``, and
        ``embed`` calls.  This avoids the TCP handshake + TLS negotiation
        overhead of creating a new client per request.

        Call ``await factory.aclose()`` to explicitly close the client
        (e.g. on application shutdown).  If the event loop changes, the
        client is automatically recreated.
    """

    api_keys: dict[str, str] = field(default_factory=dict)
    base_urls: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_BASE_URLS))
    default_max_retries: int = MAX_RETRIES

    # Runtime state (not dataclass-managed)
    _last_usage: dict[str, int] = field(default_factory=dict, init=False, repr=False)
    _client: httpx.AsyncClient | None = field(default=None, init=False, repr=False)
    _client_loop: asyncio.AbstractEventLoop | None = field(default=None, init=False, repr=False)

    # ── Connection pool management ────────────────────────────────────────

    def _get_client(self) -> httpx.AsyncClient:
        """Return the shared AsyncClient, creating it if necessary.

        If the event loop has changed since the client was created (e.g.
        across test sessions), the old client is discarded and a new one
        is created bound to the current loop.
        """
        current_loop: asyncio.AbstractEventLoop | None = None
        try:
            current_loop = asyncio.get_running_loop()
        except RuntimeError:
            current_loop = asyncio.get_event_loop()

        if self._client is not None and self._client_loop is current_loop:
            return self._client

        # Loop changed or first call — (re)create client
        if self._client is not None:
            # Old client from a different loop — close it best-effort.
            # We cannot ``await`` here (sync method), so just drop the
            # reference; httpx will GC the connection pool.
            logger.debug("Event loop changed; recreating httpx.AsyncClient")

        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(DEFAULT_TIMEOUT, connect=10.0),
            limits=httpx.Limits(
                max_connections=20,
                max_keepalive_connections=10,
                keepalive_expiry=30.0,
            ),
        )
        self._client_loop = current_loop
        return self._client

    async def aclose(self) -> None:
        """Close the persistent HTTP client.

        Call this on application shutdown to release connections cleanly.
        Safe to call multiple times.
        """
        if self._client is not None:
            await self._client.aclose()
            self._client = None
            self._client_loop = None

    # ── Provider Management ─────────────────────────────────────────────

    def list_providers(self) -> list[str]:
        """List all configured provider names."""
        return sorted(self.base_urls.keys())

    def switch_provider(self, name: str, api_key: str = "", base_url: str = "") -> bool:
        """Runtime hot-switch: register or update a provider.

        Adds/updates the API key and base URL for *name*.  Returns True
        if the provider was added or updated successfully.  Use this to
        add new providers at runtime without restarting the application.

        Example::

            mf.switch_provider("groq", api_key="<YOUR_GROQ_KEY>",
                               base_url="https://api.groq.com/openai/v1")
        """
        if not name or not name.strip():
            return False
        if api_key:
            self.api_keys[name] = api_key
        if base_url:
            self.base_urls[name] = base_url
        elif name not in self.base_urls:
            # Try to resolve from DEFAULT_BASE_URLS first
            if name in DEFAULT_BASE_URLS:
                self.base_urls[name] = DEFAULT_BASE_URLS[name]
                logger.info(
                    "Added provider '%s' from defaults (base_url=%s)", name, self.base_urls[name]
                )
            else:
                logger.warning("Provider '%s' has no base_url — set one with base_url=...", name)
                return False
        logger.info("Provider '%s' configured (key=%s)", name, "***" if api_key else "(none)")
        return True

    def remove_provider(self, name: str) -> bool:
        """Remove a provider from the runtime configuration."""
        if name in ("deepseek", "mock"):
            logger.warning("Cannot remove built-in provider: %s", name)
            return False
        removed = False
        if name in self.api_keys:
            del self.api_keys[name]
            removed = True
        if name in self.base_urls and name not in DEFAULT_BASE_URLS:
            del self.base_urls[name]
            removed = True
        if removed:
            logger.info("Provider '%s' removed", name)
        return removed

    # ── Chat with Tools (Native Function Calling) ─────────────────────────

    async def chat_with_tools(
        self,
        provider: str,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        temperature: float = 0.7,
        max_tokens: int = 4096,
        tool_choice: str = "auto",
        fallback_providers: list[str] | None = None,
    ) -> dict[str, Any]:
        """Send a chat completion with native function calling support.

        Uses the OpenAI-compatible ``tools`` parameter so the LLM can
        decide which tools to call and with what arguments — no regex
        parsing needed.

        Args:
            provider: Provider name (deepseek, openai, ...).
            model: Model identifier.
            messages: Conversation messages.
            tools: OpenAI-format tool definitions::

                [{"type": "function", "function": {
                    "name": "calculator",
                    "description": "...",
                    "parameters": {"type": "object", "properties": {...}}
                }}]

            temperature: Sampling temperature.
            max_tokens: Max response tokens.
            tool_choice: "auto", "none", or {"type":"function","function":{"name":"..."}}.
            fallback_providers: Backup providers.

        Returns:
            A dict with keys:
            - ``content``: str — text response (may be empty if only tool_calls)
            - ``tool_calls``: list[dict] — each dict has ``id``, ``name``, ``arguments`` (dict)
            - ``usage``: dict — token usage
            - ``finish_reason``: str — "stop", "tool_calls", etc.

        Raises:
            ProviderUnavailableError / ModelError: same as ``chat()``.
        """
        if provider == "mock":
            return {
                "content": await self._mock_chat(model, messages),
                "tool_calls": [],
                "usage": {},
                "finish_reason": "stop",
            }

        chain = self._build_fallback_chain(provider, fallback_providers)
        tried: list[str] = []
        for prov in chain:
            if prov == "mock":
                return {
                    "content": await self._mock_chat(model, messages),
                    "tool_calls": [],
                    "usage": {},
                    "finish_reason": "stop",
                }
            if prov not in self.base_urls:
                continue
            tried.append(prov)
            result = await self._try_fc_provider(
                prov, provider, model, messages, tools, temperature, max_tokens, tool_choice, tried
            )
            if result is not None:
                return result

        raise ModelError(
            f"All providers exhausted for FC: {', '.join(tried)}",
        )

    def _build_fallback_chain(
        self, provider: str, fallback_providers: list[str] | None
    ) -> list[str]:
        chain = [provider]
        if fallback_providers is not None:
            chain.extend(fallback_providers)
        elif provider != "openai" and "openai" in self.base_urls:
            chain.append("openai")
        return chain

    async def _try_fc_provider(
        self,
        prov: str,
        provider: str,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        temperature: float,
        max_tokens: int,
        tool_choice: str,
        tried: list[str],
    ) -> dict[str, Any] | None:
        base_url = self.base_urls[prov]
        api_key = self.api_keys.get(prov, "")
        url = f"{base_url.rstrip('/')}/chat/completions"

        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        payload = self._build_fc_payload(
            model, messages, temperature, max_tokens, tools, tool_choice
        )

        for attempt in range(1, self.default_max_retries + 1):
            try:
                client = self._get_client()
                resp = await client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
                self._last_usage = data.get("usage", {})
                msg = data["choices"][0]["message"]
                finish = data["choices"][0].get("finish_reason", "stop")

                parsed_tool_calls = self._parse_tool_calls(msg.get("tool_calls", []))

                if prov != provider:
                    logger.info("Fallback: used %s after %s failed", prov, ", ".join(tried[:-1]))

                return {
                    "content": msg.get("content") or "",
                    "tool_calls": parsed_tool_calls,
                    "usage": self._last_usage,
                    "finish_reason": finish,
                }

            except httpx.HTTPStatusError as e:
                await self._handle_fc_http_error(e, attempt, prov, model)
            except (TimeoutError, httpx.RequestError) as e:
                await self._handle_fc_request_error(e, attempt, prov, model)

        logger.warning("FC provider %s exhausted after %d retries", prov, self.default_max_retries)
        return None

    def _build_fc_payload(
        self,
        model: str,
        messages: list[dict[str, Any]],
        temperature: float,
        max_tokens: int,
        tools: list[dict[str, Any]],
        tool_choice: str,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "tools": tools,
            "tool_choice": tool_choice,
        }
        if tool_choice != "auto":
            payload["thinking"] = {"type": "disabled"}
        return payload

    @staticmethod
    def _parse_tool_calls(raw_tool_calls: list) -> list[dict[str, Any]]:
        parsed_tool_calls = []
        for tc in raw_tool_calls:
            func = tc.get("function", {})
            args_str = func.get("arguments", "{}")
            try:
                args = json.loads(args_str) if isinstance(args_str, str) else args_str
            except json.JSONDecodeError:
                args = {"raw": args_str}
            parsed_tool_calls.append(
                {
                    "id": tc.get("id", ""),
                    "name": func.get("name", ""),
                    "arguments": args,
                }
            )
        return parsed_tool_calls

    async def _handle_fc_http_error(
        self, e: httpx.HTTPStatusError, attempt: int, prov: str, model: str
    ) -> Exception:
        logger.warning(
            "FC HTTP %d on attempt %d/%d for %s/%s: %s",
            e.response.status_code,
            attempt,
            self.default_max_retries,
            prov,
            model,
            e.response.text[:200],
        )
        if attempt < self.default_max_retries:
            await _exp_backoff(attempt)
        return e

    async def _handle_fc_request_error(
        self, e: Exception, attempt: int, prov: str, model: str
    ) -> Exception:
        logger.warning(
            "FC request failed on attempt %d/%d for %s/%s: %s",
            attempt,
            self.default_max_retries,
            prov,
            model,
            e,
        )
        if attempt < self.default_max_retries:
            await _exp_backoff(attempt)
        return e

    # ── Chat ───────────────────────────────────────────────────────────────

    async def _try_chat_provider(
        self,
        prov: str,
        provider: str,
        model: str,
        messages: list[dict[str, Any]],
        temperature: float,
        max_tokens: int,
        tried: list[str],
    ) -> str | None:
        base_url = self.base_urls[prov]
        api_key = self.api_keys.get(prov, "")
        url = f"{base_url.rstrip('/')}/chat/completions"

        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        for attempt in range(1, self.default_max_retries + 1):
            try:
                client = self._get_client()
                resp = await client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
                self._last_usage = data.get("usage", {})
                if prov != provider:
                    logger.info("Fallback: used %s after %s failed", prov, ", ".join(tried[:-1]))
                return data["choices"][0]["message"]["content"]
            except httpx.HTTPStatusError as e:
                await self._handle_chat_http_error(e, attempt, prov, model)
            except (TimeoutError, httpx.RequestError) as e:
                await self._handle_chat_request_error(e, attempt, prov, model)

        logger.warning(
            "Provider %s exhausted after %d retries, trying next",
            prov,
            self.default_max_retries,
        )
        return None  # type: ignore[return-value]

    async def _handle_chat_http_error(
        self, e: httpx.HTTPStatusError, attempt: int, prov: str, model: str
    ) -> Exception:
        logger.warning(
            "HTTP %d on attempt %d/%d for %s/%s: %s",
            e.response.status_code,
            attempt,
            self.default_max_retries,
            prov,
            model,
            e.response.text[:200],
        )
        if attempt < self.default_max_retries:
            await _exp_backoff(attempt)
        return e

    async def _handle_chat_request_error(
        self, e: Exception, attempt: int, prov: str, model: str
    ) -> Exception:
        logger.warning(
            "Request failed on attempt %d/%d for %s/%s: %s",
            attempt,
            self.default_max_retries,
            prov,
            model,
            e,
        )
        if attempt < self.default_max_retries:
            await _exp_backoff(attempt)
        return e

    async def chat(
        self,
        provider: str,
        model: str,
        messages: list[dict[str, Any]],
        temperature: float = 0.7,
        max_tokens: int = 4096,
        fallback_providers: list[str] | None = None,
    ) -> str:
        """Send a chat completion request and return the response text.

        Args:
            provider: Primary provider name (``deepseek``, ``openai``, ``ollama``,
                      ``mock``).
            model: Model identifier (e.g. ``deepseek-chat``, ``gpt-4o``).
            messages: List of message dicts with ``role`` and ``content``.
            temperature: Sampling temperature (0.0-2.0).
            max_tokens: Maximum tokens in the response.
            fallback_providers: Optional ordered list of backup providers
                                to try if the primary fails.  Each fallback
                                must be registered in ``self.base_urls``.
                                Defaults to ['openai'] if unset and a real
                                provider is configured.

        Returns:
            The response content as a string.

        Raises:
            ProviderUnavailableError: If *all* providers are exhausted.
            ModelError: If no providers are configured.
        """
        if provider == "mock":
            return await self._mock_chat(model, messages)

        chain = self._build_fallback_chain(provider, fallback_providers)
        tried: list[str] = []
        for prov in chain:
            if prov == "mock":
                return await self._mock_chat(model, messages)
            if prov not in self.base_urls:
                continue
            tried.append(prov)
            result = await self._try_chat_provider(
                prov, provider, model, messages, temperature, max_tokens, tried
            )
            if result is not None:
                return result

        raise ModelError(f"All providers exhausted: {', '.join(tried)}")

    async def chat_stream(
        self,
        provider: str,
        model: str,
        messages: list[dict[str, Any]],
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> AsyncGenerator[str, None]:
        """Stream a chat completion, yielding text chunks as they arrive.

        Args:
            provider: Provider name.
            model: Model identifier.
            messages: List of message dicts.
            temperature: Sampling temperature.
            max_tokens: Maximum tokens.

        Yields:
            Text chunks from the streaming response (typically token-by-token
            for real providers, or the full response at once for mock).

        Raises:
            ProviderUnavailableError: If the provider is unknown.
            ModelError: If all retries are exhausted.
        """
        if provider == "mock":
            response = await self._mock_chat(model, messages)
            for word in response.split():
                yield word + " "
                await asyncio.sleep(0.02)
            return

        if provider not in self.base_urls:
            raise ProviderUnavailableError(f"Unknown provider: {provider!r}")

        url, headers, payload = self._build_stream_request(
            provider, model, messages, temperature, max_tokens
        )

        last_exception: Exception | None = None
        for attempt in range(1, self.default_max_retries + 1):
            try:
                async for chunk in self._stream_response(url, headers, payload):
                    yield chunk
                return
            except httpx.HTTPStatusError as e:
                last_exception = await self._handle_stream_http_error(e, attempt, provider, model)
            except (TimeoutError, httpx.RequestError) as e:
                last_exception = await self._handle_stream_request_error(
                    e, attempt, provider, model
                )

        raise ModelError(
            f"All {self.default_max_retries} retries exhausted for {provider}/{model}",
        ) from last_exception

    def _build_stream_request(
        self,
        provider: str,
        model: str,
        messages: list[dict[str, Any]],
        temperature: float,
        max_tokens: int,
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        base_url = self.base_urls[provider]
        api_key = self.api_keys.get(provider, "")
        url = f"{base_url.rstrip('/')}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        return url, headers, payload

    async def _stream_response(
        self, url: str, headers: dict[str, str], payload: dict[str, Any]
    ) -> AsyncGenerator[str, None]:
        client = self._get_client()
        async with client.stream("POST", url, headers=headers, json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if line.startswith("data: "):
                    data_str = line[6:].strip()
                    if data_str == "[DONE]":
                        return
                    try:
                        chunk = json.loads(data_str)
                        delta = chunk["choices"][0].get("delta", {})
                        content = delta.get("content", "")
                        usage = chunk.get("usage")
                        if usage:
                            self._last_usage = usage
                        if content:
                            yield content
                    except (json.JSONDecodeError, KeyError, IndexError):
                        continue

    async def _handle_stream_http_error(
        self, e: httpx.HTTPStatusError, attempt: int, provider: str, model: str
    ) -> Exception:
        logger.warning(
            "Stream HTTP %d on attempt %d/%d for %s/%s: %s",
            e.response.status_code,
            attempt,
            self.default_max_retries,
            provider,
            model,
            e.response.text[:200],
        )
        if attempt < self.default_max_retries:
            await _exp_backoff(attempt)
        return e

    async def _handle_stream_request_error(
        self, e: Exception, attempt: int, provider: str, model: str
    ) -> Exception:
        logger.warning(
            "Stream request failed on attempt %d/%d for %s/%s: %s",
            attempt,
            self.default_max_retries,
            provider,
            model,
            e,
        )
        if attempt < self.default_max_retries:
            await _exp_backoff(attempt)
        return e

    async def stream(self, *args, **kwargs):
        """Alias for chat_stream()."""
        async for chunk in self.chat_stream(*args, **kwargs):
            yield chunk

    @property
    def last_usage(self) -> dict[str, int]:
        """Token usage from the most recent chat/chat_stream call."""
        return self._last_usage

    # ── Embeddings ─────────────────────────────────────────────────────────

    async def embed(
        self,
        provider: str,
        model: str,
        texts: list[str],
    ) -> list[list[float]]:
        """Generate embeddings for a list of texts.

        Args:
            provider: Provider name.
            model: Embedding model identifier.
            texts: List of input strings to embed.

        Returns:
            List of embedding vectors (one per input text).

        Raises:
            ProviderUnavailableError: If the provider is unknown.
            ModelError: If all retries are exhausted.
        """
        if provider == "mock":
            return await self._mock_embed(model, texts)

        if provider not in self.base_urls:
            raise ProviderUnavailableError(f"Unknown provider: {provider!r}")

        base_url = self.base_urls[provider]
        api_key = self.api_keys.get(provider, "")
        url = f"{base_url.rstrip('/')}/embeddings"

        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        payload: dict[str, Any] = {
            "model": model,
            "input": texts,
        }

        last_exception: Exception | None = None
        for attempt in range(1, self.default_max_retries + 1):
            try:
                client = self._get_client()
                resp = await client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
                return [item["embedding"] for item in data["data"]]

            except httpx.HTTPStatusError as e:
                logger.warning(
                    "Embed HTTP %d on attempt %d/%d for %s/%s: %s",
                    e.response.status_code,
                    attempt,
                    self.default_max_retries,
                    provider,
                    model,
                    e.response.text[:200],
                )
                last_exception = e
                if attempt < self.default_max_retries:
                    await _exp_backoff(attempt)

            except (TimeoutError, httpx.RequestError) as e:
                logger.warning(
                    "Embed request failed on attempt %d/%d for %s/%s: %s",
                    attempt,
                    self.default_max_retries,
                    provider,
                    model,
                    e,
                )
                last_exception = e
                if attempt < self.default_max_retries:
                    await _exp_backoff(attempt)

        raise ModelError(
            f"All {self.default_max_retries} retries exhausted for {provider}/{model} embeddings",
        ) from last_exception

    # ── Provider utilities ─────────────────────────────────────────────────

    def is_available(self, provider: str) -> bool:
        """Check whether a provider is configured and usable.

        For non-mock providers this checks the *base_urls* dict.  For
        ``mock`` it always returns ``True``.
        """
        if provider == "mock":
            return True
        return provider in self.base_urls

    def list_models(self, provider: str) -> list[str]:
        """Return known model identifiers for a provider.

        .. note::
            This returns a static list.  For dynamic discovery use the
            Ollama or OpenAI model-list endpoints directly.
        """
        known: dict[str, list[str]] = {
            "deepseek": ["deepseek-v4-flash", "deepseek-chat", "deepseek-v4-pro"],
            "openai": ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo", "text-embedding-3-small"],
            "ollama": ["llama3", "mistral", "codellama", "qwen2.5", "phi3"],
            "local": ["Qwen3-4B-Q4_K_M"],
            "glm": ["glm-4.5", "glm-4-flash", "embedding-2"],
            "kimi": ["moonshot-v1-128k", "moonshot-v1-32k", "moonshot-v1-8k"],
            "qwen": ["qwen-plus", "qwen-turbo", "qwen-max", "text-embedding-v3"],
            "grok": ["grok-3", "grok-2"],
            "mistral": ["mistral-large-latest", "mistral-medium-latest", "mistral-embed"],
            "claude": ["claude-sonnet-4-20250514", "claude-opus-4-20250514"],
            "gemini": ["gemini-2.5-pro", "gemini-2.5-flash", "text-embedding-004"],
            "mock": ["mock-model"],
        }
        return known.get(provider, [])

    # ── Mock provider ──────────────────────────────────────────────────────

    async def _mock_chat(
        self,
        model: str,
        messages: list[dict[str, Any]],
    ) -> str:
        """Return canned responses for testing."""
        last = messages[-1]["content"] if messages else ""
        return f"[Mock {model}] Received: {last[:100]}..."

    async def _mock_embed(
        self,
        model: str,
        texts: list[str],
    ) -> list[list[float]]:
        """Return zero-vectors for testing."""
        dims = {"mock-model": 128}
        dim = dims.get(model, 64)
        return [[0.0] * dim for _ in texts]


# ── Helpers ────────────────────────────────────────────────────────────────


async def _exp_backoff(attempt: int) -> None:
    """Exponential back-off: 1s, 2s, 4s."""
    delay = 2 ** (attempt - 1)
    logger.debug("Backing off %.1fs (attempt %d)", delay, attempt)
    await asyncio.sleep(delay)
