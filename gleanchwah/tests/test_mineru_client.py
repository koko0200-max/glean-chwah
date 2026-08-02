"""Unit tests for the MinerU integration client.

Fully offline: the CLI subprocess boundary and the HTTP client are
monkeypatched / injected, so no MinerU binary or httpx is required.
"""

import asyncio
import json
from pathlib import Path

import pytest

from gleanchwah.integrations import (
    MinerUCLIClient,
    MinerUError,
    MinerURestClient,
    ParsedDocument,
    get_mineru_client,
)
from gleanchwah.integrations.ingest import index_parsed_document

# ── helpers ────────────────────────────────────────────────────────────────


def _run(coro):
    return asyncio.run(coro)


class _FakeCLIClient(MinerUCLIClient):
    """CLI client whose subprocess call is replaced by a canned result."""

    def __init__(self, rc=0, err="", seed_files=None, output_dir=None):
        super().__init__(bin_path="mineru", output_dir=output_dir)
        self._rc, self._err, self._seed = rc, err, seed_files or {}

    async def _run_subprocess(self, cmd):
        out_dir = cmd[cmd.index("-o") + 1]
        for name, content in self._seed.items():
            (Path(out_dir) / name).write_text(content, "utf-8")
        return self._rc, "", self._err


class _FakeResp:
    def __init__(self, data, status=200):
        self._data, self.status_code, self.text = data, status, "err"

    def json(self):
        return self._data


class _FakeHttpClient:
    def __init__(self, data, status=200):
        self._data, self._status = data, status
        self.closed = False

    async def post(self, url, **kwargs):
        return _FakeResp(self._data, self._status)

    async def aclose(self):
        self.closed = True


# ── ParsedDocument ───────────────────────────────────────────────────────────


def test_parsed_document_defaults():
    d = ParsedDocument()
    assert d.markdown == "" and d.json == {} and d.metadata == {}


# ── CLI mode ─────────────────────────────────────────────────────────────────


def test_cli_build_command():
    cmd = MinerUCLIClient(bin_path="mineru").build_command("/tmp/x.pdf", "ch", "/out")
    assert cmd[0] == "mineru"
    assert "/tmp/x.pdf" in cmd
    assert "--lang" in cmd and "ch" in cmd
    assert "-o" in cmd and "/out" in cmd


def test_cli_parse_success(tmp_path):
    c = _FakeCLIClient(
        seed_files={"doc.md": "# Hello", "doc.json": json.dumps({"pages": 2})},
        output_dir=str(tmp_path),
    )
    src = tmp_path / "doc.pdf"
    src.write_bytes(b"%PDF")
    res = _run(c.parse(str(src), lang="ch"))
    assert isinstance(res, ParsedDocument)
    assert "Hello" in res.markdown
    assert res.json.get("pages") == 2
    assert res.metadata["mode"] == "cli"


def test_cli_parse_missing_source(tmp_path):
    c = MinerUCLIClient(output_dir=str(tmp_path))
    with pytest.raises(MinerUError):
        _run(c.parse(str(tmp_path / "nope.pdf")))


def test_cli_parse_failure_raises(tmp_path):
    c = _FakeCLIClient(rc=1, err="boom", output_dir=str(tmp_path))
    src = tmp_path / "doc.pdf"
    src.write_bytes(b"%PDF")
    with pytest.raises(MinerUError):
        _run(c.parse(str(src)))


# ── REST mode ────────────────────────────────────────────────────────────────


def test_rest_parse_success_url():
    data = {"markdown": "# Hi", "json": {"pages": 3}, "metadata": {"lang": "ch"}}
    c = MinerURestClient(endpoint="http://x:8000", client=_FakeHttpClient(data))
    res = _run(c.parse("http://example.com/a.pdf"))
    assert res.markdown == "# Hi"
    assert res.json["pages"] == 3
    assert res.metadata["mode"] == "rest"


def test_rest_parse_success_file(tmp_path):
    data = {"markdown": "body", "json": {}, "metadata": {}}
    c = MinerURestClient(endpoint="http://x:8000", client=_FakeHttpClient(data))
    src = tmp_path / "doc.pdf"
    src.write_bytes(b"%PDF")
    res = _run(c.parse(str(src)))
    assert res.markdown == "body"


def test_rest_parse_http_error():
    c = MinerURestClient(endpoint="http://x:8000", client=_FakeHttpClient({}, status=500))
    with pytest.raises(MinerUError):
        _run(c.parse("http://example.com/a.pdf"))


# ── factory ──────────────────────────────────────────────────────────────────


def test_factory_default_is_cli(monkeypatch):
    monkeypatch.delenv("GLEANCHWAH_MINERU_MODE", raising=False)
    monkeypatch.delenv("MINERU_MODE", raising=False)
    assert isinstance(get_mineru_client(), MinerUCLIClient)


def test_factory_rest_mode(monkeypatch):
    monkeypatch.setenv("GLEANCHWAH_MINERU_MODE", "rest")
    assert isinstance(get_mineru_client(), MinerURestClient)


def test_factory_rest_mode_fallback_to_short_name(monkeypatch):
    monkeypatch.delenv("GLEANCHWAH_MINERU_MODE", raising=False)
    monkeypatch.setenv("MINERU_MODE", "rest")
    assert isinstance(get_mineru_client(), MinerURestClient)


# ── RAG indexing bridge ───────────────────────────────────────────────────────


class _FakeKBManager:
    def __init__(self):
        self.calls = []

    def add_text(self, text, kb_name=None, metadata=None):
        self.calls.append((text, kb_name, metadata))
        return 3


def test_index_parsed_document_calls_add_text():
    mgr = _FakeKBManager()
    doc = ParsedDocument(markdown="# Hello", metadata={"mode": "cli", "source": "x.pdf"})
    n = index_parsed_document(doc, kb_name="kb1", manager=mgr)
    assert n == 3
    assert len(mgr.calls) == 1
    text, kb_name, meta = mgr.calls[0]
    assert text == "# Hello"
    assert kb_name == "kb1"
    # engine/source defaults are injected without clobbering caller metadata
    assert meta["engine"] == "mineru"
    assert meta["source"] == "x.pdf"


def test_index_parsed_document_skips_empty_markdown():
    mgr = _FakeKBManager()
    n = index_parsed_document(ParsedDocument(markdown="   "), manager=mgr)
    assert n == 0
    assert mgr.calls == []
