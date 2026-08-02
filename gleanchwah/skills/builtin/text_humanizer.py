"""text_humanizer - Remove AI-generated text patterns and humanize writing.

Ported and adapted from op7418/Humanizer-zh (Chinese AI text humanizer)
and the English Humanizer pattern.

Detects and rewrites common AI writing patterns: repetitive sentence
structures, overuse of transition words, generic conclusions, and
excessive hedging. Supports both Chinese and English text.
"""

from __future__ import annotations

import re
from typing import Any

skill_meta = {
    "name": "text_humanizer",
    "description": "Detect and remove AI writing patterns, humanize text for Chinese and English",
    "category": "writing",
    "version": "1.0.0",
    "source": "adapted from op7418/Humanizer-zh + English Humanizer pattern",
    "license": "MIT",
}

# AI writing pattern markers (Chinese)
_ZH_PATTERNS = [
    (r"总之[,，]", "AI常用总结词", "remove"),
    (r"综上所述[,，]", "AI常用总结词", "remove"),
    (r"总而言之[,，]", "AI常用总结词", "remove"),
    (r"值得注意的是[,，]", "AI常用过渡词", "simplify"),
    (r"需要指出的是[,，]", "AI常用过渡词", "simplify"),
    (r"众所周知[,，]", "AI套话", "remove"),
    (r"在当今社会[,，]", "AI套话", "remove"),
    (r"随着.*的发展[,，]", "AI套话句式", "simplify"),
    (r"不仅.*而且", "AI并列句式", "simplify"),
    (r"首先.*其次.*最后", "AI三段式结构", "simplify"),
    (r"在这个过程中[,，]", "AI填充句", "remove"),
    (r"从某种意义上来说[,，]", "AI模糊表达", "remove"),
    (r"这在某种程度上", "AI模糊表达", "remove"),
    (r"我们应该", "AI说教语气", "simplify"),
    (r"我们不应", "AI说教语气", "simplify"),
    (r"这不仅仅是.*更是", "AI递进套话", "simplify"),
]

# AI writing pattern markers (English)
_EN_PATTERNS = [
    (r"\bIn conclusion\b,?\s*", "AI conclusion phrase", "remove"),
    (r"\bTo summarize\b,?\s*", "AI summary phrase", "remove"),
    (r"\bIt is worth noting that\b\s*", "AI hedging", "simplify"),
    (r"\bIt should be noted that\b\s*", "AI hedging", "simplify"),
    (r"\bIt is important to note that\b\s*", "AI hedging", "simplify"),
    (r"\bIn today's (world|society|digital age)\b,?\s*", "AI cliché opener", "remove"),
    (r"\bAs we (all )?know\b,?\s*", "AI cliché", "remove"),
    (r"\bIn the realm of\b\s*", "AI pretentious phrasing", "simplify"),
    (r"\bIt's not just about\b\s*", "AI formulaic contrast", "simplify"),
    (r"\bAt the end of the day\b,?\s*", "AI cliché", "remove"),
    (r"\bLet's dive (right )?in\b\.?\s*", "AI casual opener", "remove"),
    (r"\b(Delving|Diving) into\b\s*", "AI overused participle", "simplify"),
    (r"\b(Navigating|Unlocking|Leveraging)\b", "AI buzzword", "flag"),
    (r"\b(seamlessly|robustly|comprehensively|holistically)\b", "AI adverb overload", "flag"),
]

# AI emoji/emphasis patterns
_FORMAT_PATTERNS = [
    (r"\*\*[^*]+\*\*", "AI bold overuse", "debold"),
    (r"📝|🚀|💡|🎯|✅|❌|⭐|🔥|📈|🎉", "AI emoji pattern", "remove_emoji"),
]


def _detect_language(text: str, language: str) -> str:
    if language != "auto":
        return language
    zh_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    en_chars = len(re.findall(r"[a-zA-Z]", text))
    return "zh" if zh_chars > en_chars else "en"


def _analyze_patterns(text: str, patterns: list) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for pattern, description, action in patterns:
        matches = list(re.finditer(pattern, text))
        if matches:
            findings.append(
                {
                    "pattern": pattern,
                    "description": description,
                    "action": action,
                    "count": len(matches),
                    "positions": [m.start() for m in matches],
                }
            )
    for pattern, description, action in _FORMAT_PATTERNS:
        matches = list(re.finditer(pattern, text))
        if matches:
            findings.append(
                {
                    "pattern": pattern,
                    "description": description,
                    "action": action,
                    "count": len(matches),
                    "positions": [],
                }
            )
    return findings


async def execute(args: dict, context: dict) -> str:
    """Humanize text by removing AI writing patterns.

    Args:
      - text (str): Input text to humanize (required)
      - language (str): "zh" | "en" | "auto" (default "auto")
      - intensity (str): "light" | "medium" | "aggressive" (default "medium")
      - report (bool): Return analysis report instead of rewritten text (default False)

    Returns:
        Humanized text or analysis report.
    """
    text = args.get("text", "").strip()
    if not text:
        return "❌ No text provided."

    language = args.get("language", "auto")
    intensity = args.get("intensity", "medium")
    report_mode = args.get("report", False)

    logger = context.get("logger")
    if logger:
        logger.info("text_humanizer: language=%s intensity=%s", language, intensity)

    language = _detect_language(text, language)
    patterns = _ZH_PATTERNS if language == "zh" else _EN_PATTERNS
    findings = _analyze_patterns(text, patterns)

    if report_mode:
        return _format_report(text, findings, language, intensity)

    humanized = _apply_fixes(text, findings, intensity)
    original_len = len(text)
    new_len = len(humanized)
    changes = sum(f["count"] for f in findings)

    lines = [
        "## Humanized Text",
        "",
        humanized,
        "",
        "---",
        f"*Original: {original_len} chars → Humanized: {new_len} chars | Patterns fixed: {changes}*",
    ]
    return "\n".join(lines)


def _apply_fixes(text: str, findings: list[dict], intensity: str) -> str:
    """Apply humanization fixes based on intensity level."""
    result = text

    for finding in findings:
        pattern = finding["pattern"]
        action = finding["action"]

        if action == "remove":
            # Remove the pattern entirely
            result = re.sub(pattern, "", result)
        elif action == "remove_emoji":
            result = re.sub(pattern, "", result)
        elif action == "debold":
            # Remove markdown bold
            result = re.sub(r"\*\*([^*]+)\*\*", r"\1", result)
        elif action == "simplify":
            if intensity in ("medium", "aggressive"):
                # Replace with simpler alternatives
                result = re.sub(pattern, "", result)
            # light: just flag, don't change
        elif action == "flag" and intensity == "aggressive":
            result = re.sub(pattern, "", result)

    # Clean up extra whitespace
    result = re.sub(r"\n{3,}", "\n\n", result)
    result = re.sub(r"  +", " ", result)
    result = re.sub(r"^ +", "", result, flags=re.MULTILINE)

    return result.strip()


def _format_report(text: str, findings: list[dict], language: str, intensity: str) -> str:
    """Format analysis report."""
    total_issues = sum(f["count"] for f in findings)

    lines = [
        "# AI Text Pattern Analysis Report",
        "",
        f"**Language:** {language}",
        f"**Text length:** {len(text)} characters",
        f"**Total patterns detected:** {total_issues}",
        f"**Intensity setting:** {intensity}",
        "",
    ]

    if not findings:
        lines.append(
            "✅ No significant AI writing patterns detected. Text appears naturally written."
        )
        return "\n".join(lines)

    # AI probability score
    score = min(100, total_issues * 15)
    lines.append(f"**AI-likelihood score:** {score}/100")
    lines.append("")

    lines.append("## Detected Patterns")
    lines.append("| Pattern | Description | Count | Action |")
    lines.append("|---------|-------------|-------|--------|")
    for f in findings:
        lines.append(
            f"| `{f['pattern'][:40]}` | {f['description']} | {f['count']} | {f['action']} |"
        )
    lines.append("")

    # Recommendations
    lines.append("## Recommendations")
    if score > 60:
        lines.append(
            "- 🔴 High AI-likelihood. Consider rewriting with more personal voice and varied sentence structure."
        )
    elif score > 30:
        lines.append(
            "- 🟡 Moderate AI-likelihood. Apply humanization fixes to improve naturalness."
        )
    else:
        lines.append("- 🟢 Low AI-likelihood. Text appears mostly natural.")

    lines.append("- Use `intensity=aggressive` for deeper rewriting.")
    lines.append(
        "- Focus on: sentence variety, concrete examples, personal opinions, contractions."
    )
    lines.append("")
    return "\n".join(lines)
