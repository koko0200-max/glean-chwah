"""Offline behavior tests for :mod:`gleanchwah.agents.app_agent`.

Covers the desktop-app agent templates (Excel/Chrome/Word/Outlook) in their
dependency-free fallback paths — no ``pywin32`` / ``selenium`` required, so it
runs green in CI and any sandboxed environment.
"""

import asyncio

from gleanchwah.agents.app_agent import (
    AppContext,
    ChromeAgent,
    ExcelAgent,
    OutlookAgent,
    WordAgent,
    create_app_agent,
    list_app_agents,
)


def test_app_context_defaults():
    ctx = AppContext(app_name="excel")
    assert ctx.app_name == "excel"
    assert ctx.window_title == ""
    assert ctx.process_id == 0
    assert ctx.metadata == {}


def test_base_uia_available_false_without_controller():
    assert ExcelAgent().uia_available is False
    assert ChromeAgent().uia_available is False


def test_excel_capabilities_constant():
    caps = asyncio.run(ExcelAgent().get_capabilities())
    assert "read_range" in caps
    assert "create_chart" in caps
    assert "pivot_table" in caps


def test_chrome_capabilities_constant():
    caps = asyncio.run(ChromeAgent().get_capabilities())
    assert "navigate" in caps
    assert "screenshot" in caps


def test_word_outlook_are_reserved_slots():
    # Reserved agents must report a connect() failure without raising.
    assert asyncio.run(WordAgent().connect(AppContext("word"))) is False
    assert asyncio.run(OutlookAgent().connect(AppContext("outlook"))) is False


def test_word_outlook_capabilities_labeled():
    word_caps = asyncio.run(WordAgent().get_capabilities())
    outlook_caps = asyncio.run(OutlookAgent().get_capabilities())
    assert "convert_to_pdf" in word_caps
    assert "extract_text" in word_caps
    assert "send_email" in outlook_caps
    assert "download_attachments" in outlook_caps


def test_create_app_agent_registry():
    assert isinstance(create_app_agent("excel"), ExcelAgent)
    assert isinstance(create_app_agent("chrome"), ChromeAgent)
    assert isinstance(create_app_agent("word"), WordAgent)
    assert isinstance(create_app_agent("outlook"), OutlookAgent)
    assert create_app_agent("does-not-exist") is None


def test_list_app_agents_surface():
    names = list_app_agents()
    assert set(names) >= {"excel", "chrome", "word", "outlook"}
