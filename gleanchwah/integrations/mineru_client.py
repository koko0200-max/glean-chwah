"""MinerU client for GleanChwah.

MinerU turns PDF / Office / image / webpage documents into LLM-Ready
Markdown + structured JSON. Because parts of MinerU (e.g. DocLayout-YOLO
model weights) are under AGPL-3.0, this module **never imports MinerU
model code**. It only talks to MinerU over:

* Mode B (CLI)  — subprocess invoking the ``mineru`` binary, reading its
  output directory. Good for local dev.
* Mode A (REST) — HTTP to a MinerU sidecar/service. Default for prod.

The framework depends only on the :class:`MinerUClient` interface and
:func:`get_mineru_client` factory. Network/subprocess boundaries are kept
injectable so the whole module is unit-testable offline (no MinerU binary,
no httpx needed for the tests).
"""

from __future__ import annotations

import asyncio
import json
import logging
import tempfile
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from gleanchwah.config import _env_get

logger = logging.getLogger("gleanchwah.integrations.mineru")

# Return type of the CLI subprocess runner: (returncode, stdout, stderr)
_CLIResult = tuple[int, str, str]


class MinerUError(Exception):
    """Raised when MinerU fails to parse a document (CLI rc != 0, HTTP !200,
    missing output, etc.). Surfaced to the API layer as HTTP 502."""


@dataclass
class ParsedDocument:
    """Normalized MinerU parse result."""

    markdown: str = ""
    json: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)


class MinerUClient(ABC):
    """Common interface for every MinerU integration mode."""

    @abstractmethod
    async def parse(self, source: str, *, lang: str = "ch") -> ParsedDocument:
        """Parse ``source`` (local path or http(s) URL) into a ParsedDocument."""
        raise NotImplementedError


class MinerUCLIClient(MinerUClient):
    """Mode B — call the ``mineru`` CLI via subprocess and read its output.

    The actual subprocess call is isolated in :meth:`_run_subprocess` so it
    can be monkeypatched in tests without a real MinerU binary.
    """

    def __init__(self, bin_path: str = "mineru", output_dir: str | None = None):
        self.bin = bin_path
        self.output_dir = output_dir

    # ── pure helpers (unit-testable without the binary) ────────────────────
    def build_command(self, source: str, lang: str, output_dir: str) -> list[str]:
        """Construct the ``mineru`` command line."""
        return [
            self.bin,
            "-p",
            source,
            "-o",
            output_dir,
            "--lang",
            lang,
        ]

    def _prepare_output_dir(self, source: str) -> str:
        if self.output_dir:
            Path(self.output_dir).mkdir(parents=True, exist_ok=True)
            return self.output_dir
        return tempfile.mkdtemp(prefix="mineru_out_")

    # ── overridable subprocess boundary (tests patch this) ─────────────────
    async def _run_subprocess(self, cmd: list[str]) -> _CLIResult:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        return (
            proc.returncode or 0,
            stdout.decode("utf-8", "replace"),
            stderr.decode("utf-8", "replace"),
        )

    @staticmethod
    def _read_outputs(out_dir: str) -> tuple[str, dict]:
        base = Path(out_dir)
        md_files = sorted(base.rglob("*.md"))
        json_files = sorted(base.rglob("*.json"))
        markdown = md_files[0].read_text("utf-8", "replace") if md_files else ""
        json_data: dict = {}
        if json_files:
            try:
                json_data = json.loads(json_files[0].read_text("utf-8", "replace"))
            except Exception as e:  # noqa: BLE001
                logger.warning("MinerU JSON output unreadable: %s", e)
        return markdown, json_data

    async def parse(self, source: str, *, lang: str = "ch") -> ParsedDocument:
        src = Path(source)
        if not src.exists():
            raise MinerUError(f"source not found: {source}")
        out_dir = self._prepare_output_dir(source)
        cmd = self.build_command(str(src), lang, out_dir)
        rc, _out, err = await self._run_subprocess(cmd)
        if rc != 0:
            raise MinerUError(f"mineru CLI failed (rc={rc}): {err[:500]}")
        markdown, json_data = self._read_outputs(out_dir)
        return ParsedDocument(
            markdown=markdown,
            json=json_data,
            metadata={"source": source, "lang": lang, "mode": "cli"},
        )


class MinerURestClient(MinerUClient):
    """Mode A — call a MinerU REST service over HTTP.

    For testability an ``httpx.AsyncClient``-compatible object can be
    injected via ``client=``
     otherwise ``httpx`` is imported lazily at
    request time (so the module has zero hard dependency on httpx).
    """

    def __init__(self, endpoint: str | None = None, client: Any = None):
        self.base: str = (
            endpoint or _env_get("GLEANCHWAH_MINERU_ENDPOINT", "") or "http://mineru:8000"
        )
        self._client = client

    def _make_client(self) -> Any:
        if self._client is not None:
            return self._client
        import httpx  # lazy: only when no client injected

        return httpx.AsyncClient(timeout=300.0, follow_redirects=True)

    async def parse(self, source: str, *, lang: str = "ch") -> ParsedDocument:
        client = self._make_client()
        try:
            url = f"{self.base.rstrip('/')}/v1/parse"
            if source.startswith(("http://", "https://")):
                resp = await client.post(url, json={"url": source, "lang": lang})
            else:
                p = Path(source)
                if not p.exists():
                    raise MinerUError(f"source not found: {source}")
                resp = await client.post(
                    url,
                    files={"file": (p.name, p.read_bytes(), "application/octet-stream")},
                    data={"lang": lang},
                )
            status = getattr(resp, "status_code", 200)
            if status != 200:
                text = getattr(resp, "text", "")[:500]
                raise MinerUError(f"MinerU REST {status}: {text}")
            data = resp.json() if hasattr(resp, "json") else {}
            # Always guarantee source/lang/mode; server metadata is merged on top
            # so callers can rely on ``mode`` being present for observability.
            merged_meta = {
                **{"source": source, "lang": lang, "mode": "rest"},
                **(data.get("metadata") or {}),
            }
            return ParsedDocument(
                markdown=data.get("markdown", ""),
                json=data.get("json") or data.get("layout") or {},
                metadata=merged_meta,
            )
        finally:
            if self._client is None:
                await client.aclose()


def get_mineru_client() -> MinerUClient:
    """Factory: pick CLI (default) or REST by ``GLEANCHWAH_MINERU_MODE`` env."""
    mode = _env_get("GLEANCHWAH_MINERU_MODE", "cli").lower()
    if mode == "rest":
        return MinerURestClient()
    return MinerUCLIClient(bin_path=_env_get("GLEANCHWAH_MINERU_BIN", "mineru"))
