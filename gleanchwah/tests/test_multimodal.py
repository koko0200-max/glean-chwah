"""Tests for the multimodal input gateway."""

import asyncio

from gleanchwah.multimodal import classify_path, process_file
from gleanchwah.multimodal.gateway import Modality


def test_classify_path():
    assert classify_path("a.png") == Modality.IMAGE
    assert classify_path("a.mp3") == Modality.AUDIO
    assert classify_path("a.html") == Modality.DOC
    assert classify_path("a.md") == Modality.TEXT
    assert classify_path("a.txt") == Modality.TEXT


def test_process_text_file(tmp_path):
    f = tmp_path / "note.txt"
    f.write_text("hello world", encoding="utf-8")
    result = asyncio.run(process_file(f))
    assert result.modality == Modality.TEXT
    assert result.text == "hello world"
    assert "hello" in result.to_prompt()


def test_process_doc_pdf_graceful(tmp_path):
    # No pypdf installed -> degraded result, no crash
    f = tmp_path / "doc.pdf"
    f.write_bytes(b"%PDF-1.4 fake")
    result = asyncio.run(process_file(f))
    assert result.modality == Modality.DOC
    assert isinstance(result.text, str)
