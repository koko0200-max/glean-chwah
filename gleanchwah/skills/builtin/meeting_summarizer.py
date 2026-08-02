"""meeting_summarizer - Meeting notes and summary generation skill.

Ported and adapted from netease-youdao/lobsterai (meeting/note-taking skill).

Processes meeting transcripts or notes to extract: key decisions, action
items, open questions, and structured summaries.
"""

from __future__ import annotations

import json
import re
from datetime import datetime

skill_meta = {
    "name": "meeting_summarizer",
    "description": "Meeting summary: extract decisions, action items, open questions from transcripts/notes",
    "category": "business",
    "version": "1.0.0",
    "source": "adapted from netease-youdao/lobsterai meeting skill",
    "license": "MIT",
}


async def execute(args: dict, context: dict) -> str:
    """Process meeting notes.

    Args:
      - action (str): "summarize" | "extract" | "minutes" | "action_items" (required)
      - text (str): Meeting transcript or notes (required)
      - meeting_title (str): Meeting title
      - meeting_date (str): Meeting date
      - participants (list[str]): List of participants
      - output_format (str): "markdown" | "json" (default "markdown")

    Returns:
        Meeting summary or extracted items.
    """
    action = args.get("action", "").strip()
    if not action:
        return "❌ No action specified. Use: summarize | extract | minutes | action_items"

    text = args.get("text", "").strip()
    if not text:
        return "❌ text (meeting notes/transcript) is required."

    logger = context.get("logger")
    if logger:
        logger.info("meeting_summarizer: action=%s text_len=%d", action, len(text))

    if action == "summarize":
        return _summarize(args)
    elif action == "extract":
        return _extract_all(args)
    elif action == "minutes":
        return _format_minutes(args)
    elif action == "action_items":
        return _extract_action_items(args)
    else:
        return f"❌ Unknown action: {action}"


def _summarize(args: dict) -> str:
    """Generate a concise meeting summary."""
    text = args.get("text", "")
    title = args.get("meeting_title", "会议纪要")
    date = args.get("meeting_date", datetime.now().strftime("%Y-%m-%d"))

    # Extract key elements
    decisions = _find_decisions(text)
    actions = _find_action_items(text)
    questions = _find_open_questions(text)
    topics = _identify_topics(text)

    lines = [
        f"# {title}",
        "",
        f"**日期:** {date}",
        f"**参会人:** {', '.join(args.get('participants', ['未记录']))}",
        "",
        "## 会议摘要",
        "",
    ]

    # Brief summary (first few substantive sentences)
    sentences = re.split(r"[。！？\n.!?]", text)
    key_sentences = [s.strip() for s in sentences if len(s.strip()) > 15][:3]
    if key_sentences:
        summary = "。".join(key_sentences) + "。"
        lines.append(summary)
    else:
        lines.append("（请补充会议主要内容）")
    lines.append("")

    # Topics discussed
    if topics:
        lines.append("## 讨论议题")
        for i, topic in enumerate(topics, 1):
            lines.append(f"{i}. {topic}")
        lines.append("")

    # Decisions
    if decisions:
        lines.append("## 决议事项")
        for i, d in enumerate(decisions, 1):
            lines.append(f"{i}. {d}")
        lines.append("")

    # Action items
    if actions:
        lines.append("## 待办事项")
        for a in actions:
            lines.append(f"- [ ] {a}")
        lines.append("")

    # Open questions
    if questions:
        lines.append("## 待解决问题")
        for q in questions:
            lines.append(f"- {q}")
        lines.append("")

    if not decisions and not actions and not questions:
        lines.append("ℹ️ 未自动检测到明确的决议、待办或问题，建议手动补充。")

    return "\n".join(lines)


def _extract_all(args: dict) -> str:
    """Extract all structured elements from meeting notes."""
    text = args.get("text", "")

    decisions = _find_decisions(text)
    actions = _find_action_items(text)
    questions = _find_open_questions(text)
    risks = _find_risks(text)
    metrics = _find_metrics(text)

    result = {
        "decisions": decisions,
        "action_items": actions,
        "open_questions": questions,
        "risks": risks,
        "metrics_mentioned": metrics,
    }

    if args.get("output_format") == "json":
        return json.dumps(result, ensure_ascii=False, indent=2)

    lines = ["# 会议要素提取", ""]

    categories = [
        ("决议事项", decisions, "✅"),
        ("待办事项", actions, "📋"),
        ("待解决问题", questions, "❓"),
        ("风险提示", risks, "⚠️"),
        ("提及指标", metrics, "📊"),
    ]

    for title, items, icon in categories:
        if items:
            lines.append(f"## {icon} {title}")
            for i, item in enumerate(items, 1):
                lines.append(f"{i}. {item}")
            lines.append("")

    if not any(items for _, items, _ in categories):
        lines.append("ℹ️ 未自动提取到结构化要素。")

    return "\n".join(lines)


def _format_minutes(args: dict) -> str:
    """Format as formal meeting minutes."""
    text = args.get("text", "")
    title = args.get("meeting_title", "会议纪要")
    date = args.get("meeting_date", datetime.now().strftime("%Y-%m-%d"))
    participants = args.get("participants", [])

    decisions = _find_decisions(text)
    actions = _find_action_items(text)

    lines = [
        f"# {title}",
        "",
        "| 项目 | 内容 |",
        "|------|------|",
        f"| 会议日期 | {date} |",
        f"| 参会人员 | {', '.join(participants) if participants else '未记录'} |",
        "| 记录人 | GleanChwah自动生成 |",
        "",
        "---",
        "",
        "## 一、会议背景",
        "",
        _extract_background(text),
        "",
        "## 二、讨论内容",
        "",
    ]

    # Split text into discussion sections
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    for i, para in enumerate(paragraphs[:10], 1):
        # Clean up paragraph
        clean = re.sub(r"\s+", " ", para)[:200]
        lines.append(f"{i}. {clean}")
        lines.append("")

    lines.append("## 三、决议事项")
    lines.append("")
    if decisions:
        for i, d in enumerate(decisions, 1):
            lines.append(f"{i}. {d}")
    else:
        lines.append("（未检测到明确决议）")
    lines.append("")

    lines.append("## 四、待办事项")
    lines.append("")
    if actions:
        lines.append("| 序号 | 事项 | 负责人 | 截止日期 | 状态 |")
        lines.append("|------|------|--------|---------|------|")
        for i, a in enumerate(actions, 1):
            # Try to extract assignee and deadline
            assignee = _extract_assignee(a)
            deadline = _extract_deadline(a)
            lines.append(f"| {i} | {a[:50]} | {assignee} | {deadline} | 待处理 |")
    else:
        lines.append("（未检测到待办事项）")
    lines.append("")

    lines.append("## 五、下次会议")
    lines.append("")
    lines.append("- **时间:** 待定")
    lines.append("- **议题:** 待确定")
    lines.append("")
    lines.append("---")
    lines.append(
        f"*本纪要由 GleanChwah meeting_summarizer 自动生成 · {datetime.now().strftime('%Y-%m-%d %H:%M')}*"
    )

    return "\n".join(lines)


def _extract_action_items(args: dict) -> str:
    """Extract only action items."""
    text = args.get("text", "")
    actions = _find_action_items(text)

    if not actions:
        return "ℹ️ 未检测到待办事项。"

    lines = [
        "# 待办事项清单",
        "",
        "| 序号 | 事项 | 负责人 | 截止日期 | 优先级 |",
        "|------|------|--------|---------|--------|",
    ]
    for i, action in enumerate(actions, 1):
        assignee = _extract_assignee(action)
        deadline = _extract_deadline(action)
        priority = (
            "高" if any(w in action for w in ["立即", "尽快", "urgent", "今天", "明天"]) else "中"
        )
        lines.append(f"| {i} | {action[:60]} | {assignee} | {deadline} | {priority} |")

    lines.extend(["", f"**共 {len(actions)} 项待办**"])
    return "\n".join(lines)


# ── Extraction helpers ─────────────────────────────────────────


def _find_decisions(text: str) -> list[str]:
    """Find decision statements in text."""
    patterns = [
        r"(?:决定|同意|通过|批准|确认|敲定|达成共识|决议)[^。！？\n]{5,80}",
        r"(?:一致认为|大家同意|全体通过)[^。！？\n]{5,80}",
        r"(?:方案[ABCD定]+|选定|采用)[^。！？\n]{3,60}",
    ]
    results: list[str] = []
    for pattern in patterns:
        matches = re.findall(pattern, text)
        results.extend(matches)
    # Deduplicate
    seen: set[str] = set()
    unique: list[str] = []
    for r in results:
        if r not in seen:
            seen.add(r)
            unique.append(r)
    return unique[:10]


def _find_action_items(text: str) -> list[str]:
    """Find action items in text."""
    patterns = [
        r"(?:需要|请|安排|负责|跟进|落实|推进|完成|提交|发送|准备|确认)[^。！？\n]{5,80}",
        r"(?:TODO|待办|action)[^。！？\n]{3,60}",
        r"(?:由|让).{1,10}(?:负责|跟进|处理|完成|提交)[^。！？\n]{3,60}",
        r"(?:下周|本周|月底|下月|尽快|立即|按时).{1,60}",
    ]
    results: list[str] = []
    for pattern in patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        results.extend(matches)
    seen: set[str] = set()
    unique: list[str] = []
    for r in results:
        r = r.strip()
        if r and r not in seen:
            seen.add(r)
            unique.append(r)
    return unique[:15]


def _find_open_questions(text: str) -> list[str]:
    """Find open questions."""
    # Find sentences ending with ?
    questions = re.findall(r"[^。！\n？\?]{5,80}[？\?]", text)
    # Also look for "待确认" patterns
    pending = re.findall(r"(?:待确认|待定|待讨论|待解决|需要进一步)[^。！？\n]{3,60}", text)
    all_q = questions + pending
    seen: set[str] = set()
    unique: list[str] = []
    for q in all_q:
        q = q.strip()
        if q and q not in seen:
            seen.add(q)
            unique.append(q)
    return unique[:10]


def _find_risks(text: str) -> list[str]:
    """Find risk-related mentions."""
    patterns = [
        r"(?:风险|隐患|问题|挑战|困难|瓶颈|障碍)[^。！？\n]{5,60}",
        r"(?:可能会|可能导致|有风险|存在风险)[^。！？\n]{5,60}",
    ]
    results: list[str] = []
    for pattern in patterns:
        matches = re.findall(pattern, text)
        results.extend(matches)
    return list(set(results))[:5]


def _find_metrics(text: str) -> list[str]:
    """Find mentioned metrics/numbers."""
    patterns = [
        r"[\u4e00-\u9fff]{2,8}[：:]\s*\d+(?:\.\d+)?[%万亿元倍]?",
        r"\d+(?:\.\d+)?[%万亿元倍](?:以上|左右|左右)?[^。！？\n]{0,20}",
    ]
    results: list[str] = []
    for pattern in patterns:
        matches = re.findall(pattern, text)
        results.extend(matches)
    return list(set(results))[:10]


def _identify_topics(text: str) -> list[str]:
    """Identify discussed topics from text structure."""
    # Look for headings or topic markers
    topics: list[str] = []

    # Markdown headings
    for match in re.finditer(r"^#{1,3}\s+(.+)$", text, re.MULTILINE):
        topics.append(match.group(1).strip())

    # Chinese topic markers
    for match in re.finditer(r"(?:关于|对于|就|针对)([^，,。！？\n]{2,15})", text):
        topic = match.group(1).strip()
        if topic not in topics:
            topics.append(topic)

    return topics[:8]


def _extract_background(text: str) -> str:
    """Extract meeting background from first paragraph."""
    first_para = text.split("\n\n")[0] if "\n\n" in text else text[:200]
    return first_para.strip()[:200]


def _extract_assignee(action: str) -> str:
    """Try to extract assignee from action item text."""
    patterns = [
        r"(?:由|让|请)(.{1,8}?)(?:负责|跟进|处理|完成|提交|准备)",
        r"(.{1,8}?)(?:负责|跟进|处理)",
    ]
    for pattern in patterns:
        match = re.search(pattern, action)
        if match:
            return match.group(1).strip()
    return "待分配"


def _extract_deadline(action: str) -> str:
    """Try to extract deadline from action item text."""
    patterns = [
        r"(下周|本周|月底|下月|本月底|下月底|今天|明天|后天|周[一二三四五六日])",
        r"(\d{1,2}月\d{1,2}日?)",
        r"(\d{4}-\d{2}-\d{2})",
        r"(尽快|立即|urgent|ASAP)",
    ]
    for pattern in patterns:
        match = re.search(pattern, action, re.IGNORECASE)
        if match:
            return match.group(1)
    return "待定"
