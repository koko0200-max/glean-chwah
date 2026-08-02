"""Quality gate for foraged / crystallized skill notes.

Implements lightweight, dependency-free heuristic checks inspired by the
"hallmark" 57-gate slop detector. The goal is to block obvious anti-patterns
(hardcoded secrets, empty shells, placeholder floods, encoding corruption)
*before* a candidate note is crystallized into a reusable ``Skill`` or
accepted by the L1 sandbox self-check loop.

Pure standard library — safe to import and test offline.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

__all__ = [
    "GateIssue",
    "GateVerdict",
    "Severity",
    "check_skill_markdown",
    "evaluate_file",
    "evaluate_text",
]


class Severity(StrEnum):
    """Issue severity.

    P0: must block (reject) — e.g. a leaked secret.
    P1: needs human review — e.g. an empty shell or placeholder flood.
    P2: advisory only — e.g. minor encoding artifact.
    """

    P0 = "P0"
    P1 = "P1"
    P2 = "P2"


@dataclass
class GateIssue:
    severity: Severity
    rule: str
    message: str
    line: int | None = None

    def __str__(self) -> str:
        loc = f":{self.line}" if self.line else ""
        return f"[{self.severity.value}][{self.rule}]{loc} {self.message}"


@dataclass
class GateVerdict:
    decision: str  # ACCEPT | REVIEW | REJECT
    issues: list[GateIssue]

    @property
    def has_p0(self) -> bool:
        return any(i.severity is Severity.P0 for i in self.issues)


# ── rule matchers ────────────────────────────────────────────────────────
# High-confidence secret / token literals. Tuned to avoid flagging the
# placeholder text used inside SKILL.md templates (which uses ``{name}`` etc.).
_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"""(?:api_key|apikey|secret|password|passwd|token|access_token|private_key)\s*[=:]\s*['"][A-Za-z0-9_\-]{16,}['"]""",
            re.I,
        ),
        "hardcoded-secret",
    ),
    (re.compile(r"""sk-[A-Za-z0-9]{20,}"""), "openai-key-literal"),
    (re.compile(r"""ghp_[A-Za-z0-9]{20,}"""), "github-pat-literal"),
    (re.compile(r"""xox[baprs]-[A-Za-z0-9\-]{10,}"""), "slack-token-literal"),
    (re.compile(r"""AKIA[0-9A-Z]{16}"""), "aws-key-literal"),
]

_OVERLONG_LINE = 1000
_MAX_ISSUES = 20
_MIN_BODY_CHARS = 30


def _strip_frontmatter(text: str) -> str:
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            return text[end + 4 :]
    return text


def check_skill_markdown(text: str) -> list[GateIssue]:
    """Return heuristic issues found in a skill-markdown note."""
    issues: list[GateIssue] = []
    lines = text.splitlines()
    for i, line in enumerate(lines, 1):
        for pat, rule in _SECRET_PATTERNS:
            if pat.search(line):
                issues.append(
                    GateIssue(
                        Severity.P0,
                        rule,
                        "检测到可能的硬编码密钥/令牌,必须移除后再结晶",
                        i,
                    ),
                )
        if len(line) > _OVERLONG_LINE:
            issues.append(
                GateIssue(
                    Severity.P1,
                    "overlong-line",
                    f"单行过长({len(line)} > {_OVERLONG_LINE} 字符)",
                    i,
                ),
            )

    # Empty / hollow body (after frontmatter)
    body = _strip_frontmatter(text)
    if len(body.strip()) < _MIN_BODY_CHARS:
        issues.append(
            GateIssue(
                Severity.P1,
                "body-too-short",
                "正文内容过短,可能是空壳笔记",
                None,
            ),
        )

    # Placeholder flood (TODO/FIXME/XXX/WIP/TBD)
    placeholder = len(re.findall(r"\b(TODO|FIXME|XXX|WIP|TBD)\b", text))
    if placeholder >= 5:
        issues.append(
            GateIssue(
                Severity.P1,
                "placeholder-flood",
                f"含 {placeholder} 处占位标记,内容可能未完成",
                None,
            ),
        )

    # Encoding corruption (U+FFFD replacement char)
    if "\ufffd" in text:
        issues.append(
            GateIssue(
                Severity.P2,
                "encoding-garble",
                "检测到乱码替换符(U+FFFD),可能编码损坏",
                None,
            ),
        )

    return issues[:_MAX_ISSUES]


def evaluate_text(text: str) -> GateVerdict:
    """Classify a note as ACCEPT / REVIEW / REJECT based on findings."""
    issues = check_skill_markdown(text)
    if any(i.severity is Severity.P0 for i in issues):
        return GateVerdict("REJECT", issues)
    if any(i.severity is Severity.P1 for i in issues):
        return GateVerdict("REVIEW", issues)
    return GateVerdict("ACCEPT", issues)


def evaluate_file(path: str | Path) -> GateVerdict:
    return evaluate_text(Path(path).read_text("utf-8", errors="replace"))
