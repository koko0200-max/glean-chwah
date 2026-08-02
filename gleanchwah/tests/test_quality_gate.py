"""Tests for the quality gate (offline, no third-party deps)."""

from __future__ import annotations

from gleanchwah.learning.forage.quality_gate import (
    Severity,
    evaluate_text,
)

GOOD = """---
name: demo
description: demo skill
category: forage
version: 0.1.0
---
# demo

This skill retries transient failures with exponential backoff and
circuit breaking. Use it for outbound HTTP calls and memory recall.
"""


def test_accept_clean_note() -> None:
    v = evaluate_text(GOOD)
    assert v.decision == "ACCEPT"
    assert not v.has_p0


def test_reject_hardcoded_secret() -> None:
    bad = GOOD + "\ntoken = 'abcdefghijklmnopqrstuvwxyz012345'\n"
    v = evaluate_text(bad)
    assert v.decision == "REJECT"
    assert any(i.severity is Severity.P0 for i in v.issues)


def test_reject_openai_key_literal() -> None:
    bad = GOOD + "\nYOUR_DEEPSEEK_API_KEY\n"
    v = evaluate_text(bad)
    assert v.decision == "REJECT"


def test_reject_github_pat_literal() -> None:
    bad = GOOD + "\nghp_abcdefghijklmnopqrstuvwx\n"
    v = evaluate_text(bad)
    assert v.decision == "REJECT"


def test_review_short_body() -> None:
    short = "---\nname: x\ndescription: y\ncategory: forage\nversion: 0.1.0\n---\n\ntiny\n"
    v = evaluate_text(short)
    assert v.decision == "REVIEW"


def test_review_placeholder_flood() -> None:
    flood = (
        "---\nname: x\ndescription: y\ncategory: forage\nversion: 0.1.0\n---\n" + "TODO fix\n" * 6
    )
    v = evaluate_text(flood)
    assert v.decision == "REVIEW"


def test_encoding_garble_is_advisory_only() -> None:
    garb = GOOD.replace("demo", "demo\ufffd")
    v = evaluate_text(garb)
    # U+FFFD is P2 advisory 鈥?must not flip a clean note to REJECT.
    assert v.decision != "REJECT"
