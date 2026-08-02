"""Regression tests for AGPL isolation of DocParser.

These guarantee the core ``gleanchwah.document.parser`` module never imports
MinerU's AGPL model code (magic_pdf) and that real document parsing is
delegated to the isolated subprocess/REST client in
``gleanchwah.integrations.mineru_client``.
"""

import inspect
import sys
from pathlib import Path

import gleanchwah.document.parser as parser_module
from gleanchwah.document.parser import DocParser
from gleanchwah.integrations.mineru_client import ParsedDocument


def _parser_source() -> str:
    return Path(inspect.getfile(parser_module)).read_text("utf-8", "replace")


def _parser_imports() -> list[str]:
    """Return the fully-qualified module names actually imported by the parser
    module (ignores docstrings/comments, which a naive substring check would
    false-positive on)."""
    import ast

    tree = ast.parse(_parser_source())
    mods: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.extend(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):  # noqa: SIM102
            if node.module:
                mods.append(node.module)
    return mods


def _parser_used_names() -> set[str]:
    import ast

    tree = ast.parse(_parser_source())
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}


def test_parser_module_does_not_import_magic_pdf():
    # Static guard: the module source must not contain a direct import of the
    # AGPL magic_pdf SDK. Use AST (not substring) so the docstring sentence
    # "does NOT import magic_pdf" is correctly ignored.
    mods = _parser_imports()
    assert not any(m == "magic_pdf" or m.startswith("magic_pdf.") for m in mods)
    # No use of the legacy AGPL pipe classes either.
    used = _parser_used_names()
    assert "UNIPipe" not in used
    assert "OCRPipe" not in used
    # And it must not be in sys.modules as a side effect of importing parser.
    assert "magic_pdf" not in sys.modules


def test_available_reflects_isolated_config(monkeypatch):
    # CLI mode, no binary on PATH -> not available.
    for key in (
        "GLEANCHWAH_MINERU_MODE",
        "MINERU_MODE",
        "GLEANCHWAH_MINERU_ENDPOINT",
        "MINERU_ENDPOINT",
        "GLEANCHWAH_MINERU_BIN",
        "MINERU_BIN",
    ):
        monkeypatch.delenv(key, raising=False)
    assert DocParser().available is False

    # REST mode with an explicit endpoint -> available (isolated sidecar).
    monkeypatch.setenv("GLEANCHWAH_MINERU_MODE", "rest")
    monkeypatch.setenv("GLEANCHWAH_MINERU_ENDPOINT", "http://mineru-test:8000")
    assert DocParser().available is True

    # REST mode without endpoint -> not available.
    monkeypatch.delenv("GLEANCHWAH_MINERU_ENDPOINT", raising=False)
    monkeypatch.delenv("MINERU_ENDPOINT", raising=False)
    assert DocParser().available is False


def test_available_fallback_to_short_env_names(monkeypatch):
    for key in (
        "GLEANCHWAH_MINERU_MODE",
        "MINERU_MODE",
        "GLEANCHWAH_MINERU_ENDPOINT",
        "MINERU_ENDPOINT",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("MINERU_MODE", "rest")
    monkeypatch.setenv("MINERU_ENDPOINT", "http://mineru-test:8000")
    assert DocParser().available is True


class _FakeClient:
    def __init__(self):
        self.calls = []

    async def parse(self, source, *, lang="ch"):
        self.calls.append((source, lang))
        return ParsedDocument(
            markdown="# Parsed by isolated client",
            json={"pages": 2},
            metadata={"source": source, "lang": lang, "mode": "rest"},
        )


def test_process_pdf_uses_isolated_client(monkeypatch, tmp_path):
    monkeypatch.setenv("GLEANCHWAH_MINERU_MODE", "rest")
    monkeypatch.setenv("GLEANCHWAH_MINERU_ENDPOINT", "http://mineru-test:8000")

    fake = _FakeClient()
    # Patch the lazy import target inside the parser module.
    monkeypatch.setattr(
        "gleanchwah.integrations.mineru_client.get_mineru_client",
        lambda: fake,
    )

    f = tmp_path / "doc.pdf"
    f.write_bytes(b"%PDF-1.4 fake")

    result = DocParser().process_file(f)
    assert result.error in (None, "")
    assert result.markdown == "# Parsed by isolated client"
    assert result.metadata.get("engine") == "mineru"
    # Client was actually invoked (delegation, not in-process magic_pdf).
    assert len(fake.calls) == 1
    assert str(f) in fake.calls[0][0]


def test_process_txt_never_uses_client(monkeypatch, tmp_path):
    # Even if an isolated backend is configured, plain-text files stay
    # in-process (no client invocation).
    monkeypatch.setenv("GLEANCHWAH_MINERU_MODE", "rest")
    monkeypatch.setenv("GLEANCHWAH_MINERU_ENDPOINT", "http://mineru-test:8000")

    fake = _FakeClient()
    monkeypatch.setattr(
        "gleanchwah.integrations.mineru_client.get_mineru_client",
        lambda: fake,
    )

    f = tmp_path / "note.txt"
    f.write_text("Hello world\n", encoding="utf-8")

    result = DocParser().process_file(f)
    assert "Hello" in (result.text or "")
    assert fake.calls == []  # client must NOT be used for text-like files
