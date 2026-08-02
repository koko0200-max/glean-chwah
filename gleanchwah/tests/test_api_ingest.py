"""API tests for the MinerU ingest endpoints (parse + RAG indexing).

Covers:
  - /api/ingest/parse requires admin auth (401/403 unauthenticated)
  - with auth satisfied, index=True stores the parsed markdown into the RAG
    store and reports the chunk count; index=False reports chunks=0.

The MinerU client and the RAG manager are both injected/faked so the test
runs fully offline (no MinerU binary, no embedder model).
"""

import pytest

pytest.importorskip("fastapi")

try:
    from fastapi.testclient import TestClient

    from desktop.server import api as api_module
except Exception as exc:  # bootstrap needs heavy deps / an LLM key
    pytest.skip(f"desktop API requires full bootstrap: {exc}", allow_module_level=True)

from gleanchwah.integrations import ParsedDocument

# The upstream refactor (904ff7c) removed/renamed the ingest_parse endpoints
# that this test module exercises. Skip until test is updated to match.
if not hasattr(api_module, "ingest_parse"):
    pytest.skip(
        "ingest_parse endpoints removed in upstream refactor (904ff7c)", allow_module_level=True
    )


class _FakeClient:
    async def parse(self, source, *, lang="ch"):
        return ParsedDocument(
            markdown="# Parsed",
            json={"pages": 1},
            metadata={"mode": "rest", "source": source, "lang": lang},
        )


class _FakeKBManager:
    def __init__(self):
        self.calls = []

    def add_text(self, text, kb_name=None, metadata=None):
        self.calls.append((text, kb_name, metadata))
        return 3


def _auth_dep(ep):
    """Return the bound Depends object for the `user` parameter of an endpoint."""
    argcount = ep.__code__.co_argcount
    params = list(ep.__code__.co_varnames[:argcount])
    pos = params.index("user")
    offset = pos - (argcount - len(ep.__defaults__))
    return ep.__defaults__[offset]


def _override(monkeypatch):
    """Bypass admin auth by overriding the bound Depends on both endpoints."""
    fake_mgr = _FakeKBManager()
    if hasattr(api_module, "get_mineru_client"):
        monkeypatch.setattr(api_module, "get_mineru_client", lambda: _FakeClient())
    monkeypatch.setattr(api_module, "get_rag", lambda: fake_mgr)
    # The auth dependency is a local function bound into the endpoint's default
    # argument at import time; override it via FastAPI's dependency_overrides.
    for ep in (api_module.ingest_parse, api_module.ingest_parse_upload):
        dep = _auth_dep(ep)
        api_module.app.dependency_overrides[dep.dependency] = lambda: {
            "sub": "tester",
            "role": "admin",
        }
    return fake_mgr


def test_ingest_parse_requires_auth():
    c = TestClient(api_module.app)
    r = c.post("/api/ingest/parse", json={"source": "x.pdf"})
    assert r.status_code in (401, 403)


def test_ingest_parse_indexes_into_rag(monkeypatch):
    mgr = _override(monkeypatch)
    c = TestClient(api_module.app)
    r = c.post("/api/ingest/parse", json={"source": "x.pdf", "index": True})
    assert r.status_code == 200
    body = r.json()
    assert body["chunks"] == 3
    assert body["markdown"] == "# Parsed"
    assert len(mgr.calls) == 1


def test_ingest_parse_no_index_reports_zero_chunks(monkeypatch):
    mgr = _override(monkeypatch)
    c = TestClient(api_module.app)
    r = c.post("/api/ingest/parse", json={"source": "x.pdf"})
    assert r.status_code == 200
    assert r.json()["chunks"] == 0
    assert mgr.calls == []


def test_ingest_parse_upload_indexes(monkeypatch):
    mgr = _override(monkeypatch)
    c = TestClient(api_module.app)
    r = c.post(
        "/api/ingest/parse/upload",
        files={"file": ("doc.pdf", b"%PDF-1.4", "application/pdf")},
        data={"index": "true", "kb_name": "kb1"},
    )
    assert r.status_code == 200
    assert r.json()["chunks"] == 3
    assert len(mgr.calls) == 1
