"""continuous_learner - Experience accumulation and self-improvement skill.

Ported and adapted from affaan-m/everything-claude-code (continuous
learning v2) and OpenSkill self-evolution framework.

Accumulates execution outcomes, identifies patterns in successes/failures,
and generates actionable learning notes for future improvement.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

skill_meta = {
    "name": "continuous_learner",
    "description": "Experience accumulation, pattern detection in outcomes, and learning note generation",
    "category": "ai",
    "version": "1.0.0",
    "source": "adapted from affaan-m/everything-claude-code continuous learning v2",
    "license": "MIT",
}


async def execute(args: dict, context: dict) -> str:
    """Run a continuous learning operation.

    Args:
      - action (str): "record" | "review" | "patterns" | "recommendations" | "stats" (required)
      - experience (dict): For "record" — {task, skill, outcome, duration, notes}
      - store_path (str): Path to experience store JSON file
      - lookback (int): Number of recent experiences to analyze (default 50)
      - skill_filter (str): Filter by skill name

    Returns:
        Learning report or statistics.
    """
    action = args.get("action", "").strip()
    if not action:
        return "❌ No action specified. Use: record | review | patterns | recommendations | stats"

    store_path = args.get("store_path", "experience_store.json")
    logger = context.get("logger")
    if logger:
        logger.info("continuous_learner: action=%s store=%s", action, store_path)

    if action == "record":
        return _record_experience(args, store_path)
    elif action == "review":
        return _review_experiences(args, store_path)
    elif action == "patterns":
        return _detect_patterns(args, store_path)
    elif action == "recommendations":
        return _generate_recommendations(args, store_path)
    elif action == "stats":
        return _show_stats(args, store_path)
    else:
        return f"❌ Unknown action: {action}"


def _load_store(store_path: str) -> list[dict[str, Any]]:
    """Load experience store."""
    path = Path(store_path)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def _save_store(store_path: str, data: list[dict[str, Any]]) -> None:
    """Save experience store."""
    Path(store_path).write_text(
        json.dumps(data, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )


def _record_experience(args: dict, store_path: str) -> str:
    """Record a new experience entry."""
    experience = args.get("experience", {})
    if not experience:
        return "❌ experience is required. Provide: {task, skill, outcome, duration, notes}"

    store = _load_store(store_path)

    entry = {
        "id": f"exp_{len(store) + 1:04d}",
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "task": experience.get("task", ""),
        "skill": experience.get("skill", ""),
        "outcome": experience.get("outcome", "unknown"),  # success | failure | partial
        "duration": experience.get("duration", 0),
        "error": experience.get("error", ""),
        "notes": experience.get("notes", ""),
        "tags": experience.get("tags", []),
    }

    store.append(entry)
    _save_store(store_path, store)

    return f"✅ Experience recorded: {entry['id']} — {entry['task'][:50]} ({entry['outcome']})"


def _review_experiences(args: dict, store_path: str) -> str:
    """Review recent experiences."""
    lookback = int(args.get("lookback", 20))
    skill_filter = args.get("skill_filter", "")
    store = _load_store(store_path)

    if skill_filter:
        store = [e for e in store if e.get("skill") == skill_filter]

    recent = store[-lookback:] if store else []

    if not recent:
        return "ℹ️ No experiences recorded yet. Use `action=record` to add experiences."

    lines = [
        "# 经验回顾",
        "",
        f"**显示最近:** {len(recent)} 条经验"
        + (f" (筛选: {skill_filter})" if skill_filter else ""),
        f"**总记录数:** {len(store)}",
        "",
        "| ID | 时间 | 任务 | 技能 | 结果 | 耗时 | 备注 |",
        "|-----|------|------|------|------|------|------|",
    ]

    for exp in reversed(recent):
        outcome_icon = {"success": "✅", "failure": "❌", "partial": "⚠️"}.get(
            exp.get("outcome", ""), "❓"
        )
        task = exp.get("task", "")[:30]
        notes = exp.get("notes", "")[:30]
        duration = f"{exp.get('duration', 0)}s" if exp.get("duration") else "—"
        lines.append(
            f"| {exp['id']} | {exp['timestamp'][:10]} | {task} | {exp.get('skill', '—')} | {outcome_icon} {exp.get('outcome', '—')} | {duration} | {notes} |"
        )

    return "\n".join(lines)


def _detect_patterns(args: dict, store_path: str) -> str:
    """Detect patterns in successes and failures."""
    lookback = int(args.get("lookback", 50))
    store = _load_store(store_path)
    recent = store[-lookback:] if store else []

    if len(recent) < 5:
        return "ℹ️ Not enough data for pattern detection (need at least 5 experiences)."

    by_skill = _analyze_by_skill(recent)
    by_hour = _analyze_by_hour(recent)
    top_errors = _find_error_patterns(recent)

    return _format_pattern_report(recent, by_skill, by_hour, top_errors)


def _analyze_by_skill(recent: list[dict]) -> dict[str, dict[str, int]]:
    by_skill: dict[str, dict[str, int]] = {}
    for exp in recent:
        skill = exp.get("skill", "unknown")
        if skill not in by_skill:
            by_skill[skill] = {"success": 0, "failure": 0, "partial": 0, "total": 0}
        outcome = exp.get("outcome", "unknown")
        if outcome in by_skill[skill]:
            by_skill[skill][outcome] += 1
        by_skill[skill]["total"] += 1
    return by_skill


def _analyze_by_hour(recent: list[dict]) -> dict[str, dict[str, int]]:
    by_hour: dict[str, dict[str, int]] = {}
    for exp in recent:
        ts = exp.get("timestamp", "")
        if len(ts) >= 13:
            hour = ts[11:13]
            period = (
                "morning"
                if "06" <= hour < "12"
                else "afternoon"
                if "12" <= hour < "18"
                else "evening"
            )
            if period not in by_hour:
                by_hour[period] = {"success": 0, "total": 0}
            if exp.get("outcome") == "success":
                by_hour[period]["success"] += 1
            by_hour[period]["total"] += 1
    return by_hour


def _find_error_patterns(recent: list[dict]) -> list[tuple[str, int]]:
    errors = [exp.get("error", "") for exp in recent if exp.get("error")]
    error_words: dict[str, int] = {}
    for err in errors:
        words = re.findall(r"\w+", err.lower())
        for w in words:
            if len(w) > 3:
                error_words[w] = error_words.get(w, 0) + 1
    return sorted(error_words.items(), key=lambda x: -x[1])[:10]


def _format_pattern_report(
    recent: list[dict],
    by_skill: dict[str, dict[str, int]],
    by_hour: dict[str, dict[str, int]],
    top_errors: list[tuple[str, int]],
) -> str:
    lines = [
        "# 经验模式分析",
        "",
        f"**分析样本:** {len(recent)} 条经验",
        "",
        "## 按技能成功率",
        "",
        "| 技能 | 成功 | 失败 | 部分 | 总数 | 成功率 |",
        "|------|------|------|------|------|--------|",
    ]

    for skill, counts in sorted(by_skill.items(), key=lambda x: -x[1]["total"]):
        success_rate = counts["success"] / counts["total"] * 100 if counts["total"] else 0
        lines.append(
            f"| {skill} | {counts['success']} | {counts['failure']} | {counts['partial']} | {counts['total']} | {success_rate:.0f}% |"
        )

    if by_hour:
        lines.extend(
            [
                "",
                "## 按时段成功率",
                "",
                "| 时段 | 成功 | 总数 | 成功率 |",
                "|------|------|------|--------|",
            ]
        )
        period_labels = {"morning": "上午", "afternoon": "下午", "evening": "晚间"}
        for period in ("morning", "afternoon", "evening"):
            if period in by_hour:
                rate = (
                    by_hour[period]["success"] / by_hour[period]["total"] * 100
                    if by_hour[period]["total"]
                    else 0
                )
                lines.append(
                    f"| {period_labels[period]} | {by_hour[period]['success']} | {by_hour[period]['total']} | {rate:.0f}% |"
                )

    if top_errors:
        lines.extend(["", "## 常见错误关键词", ""])
        for word, count in top_errors:
            lines.append(f"- `{word}` ({count}次)")

    lines.extend(["", "## 洞察", ""])
    best_skill = (
        max(by_skill.items(), key=lambda x: x[1]["success"] / max(x[1]["total"], 1))
        if by_skill
        else None
    )
    worst_skill = (
        min(by_skill.items(), key=lambda x: x[1]["success"] / max(x[1]["total"], 1))
        if by_skill
        else None
    )

    if best_skill:
        rate = best_skill[1]["success"] / max(best_skill[1]["total"], 1) * 100
        lines.append(f"- 🏆 最高成功率技能: {best_skill[0]} ({rate:.0f}%)")
    if worst_skill:
        rate = worst_skill[1]["success"] / max(worst_skill[1]["total"], 1) * 100
        lines.append(f"- ⚠️ 最低成功率技能: {worst_skill[0]} ({rate:.0f}%) — 需要改进")

    return "\n".join(lines)


def _generate_recommendations(args: dict, store_path: str) -> str:
    """Generate improvement recommendations based on patterns."""
    lookback = int(args.get("lookback", 50))
    store = _load_store(store_path)
    recent = store[-lookback:] if store else []

    if len(recent) < 3:
        return "ℹ️ Not enough data for recommendations. Record more experiences."

    # Analyze failures
    failures = [e for e in recent if e.get("outcome") == "failure"]
    successes = [e for e in recent if e.get("outcome") == "success"]

    lines = [
        "# 改进建议",
        "",
        f"**分析样本:** {len(recent)} 条经验",
        f"**成功:** {len(successes)} | **失败:** {len(failures)} | **部分成功:** {len(recent) - len(successes) - len(failures)}",
        "",
    ]

    recommendations: list[str] = []

    # Success rate
    success_rate = len(successes) / len(recent) * 100 if recent else 0
    if success_rate < 60:
        recommendations.append(f"整体成功率仅 {success_rate:.0f}%，建议优先排查失败任务的共性问题")
    elif success_rate > 90:
        recommendations.append(f"成功率 {success_rate:.0f}% 表现优秀，可尝试更复杂的任务")

    # Skill-specific recommendations
    by_skill: dict[str, list[str]] = {}
    for exp in recent:
        skill = exp.get("skill", "unknown")
        by_skill.setdefault(skill, []).append(exp.get("outcome", ""))

    for skill, outcomes in by_skill.items():
        fail_count = outcomes.count("failure")
        total = len(outcomes)
        if fail_count / total > 0.4:
            recommendations.append(
                f"技能 `{skill}` 失败率较高 ({fail_count}/{total})，建议检查输入参数或增加前置校验"
            )

    # Duration analysis
    durations = [e.get("duration", 0) for e in recent if e.get("duration")]
    if durations:
        avg_duration = sum(durations) / len(durations)
        slow_tasks = [e for e in recent if e.get("duration", 0) > avg_duration * 2]
        if slow_tasks:
            recommendations.append(
                f"发现 {len(slow_tasks)} 个耗时异常任务（超过平均的2倍），建议优化或拆分"
            )

    # Error frequency
    errors = [e.get("error", "") for e in failures if e.get("error")]
    if errors:
        recommendations.append(f"失败任务中有 {len(errors)} 个包含错误信息，建议建立错误处理模板")

    lines.append("## 建议")
    for i, rec in enumerate(recommendations, 1):
        lines.append(f"{i}. {rec}")

    if not recommendations:
        lines.append("✅ 当前表现良好，暂无紧急改进项。")

    # Action plan
    lines.extend(
        [
            "",
            "## 行动计划模板",
            "",
            "| 优先级 | 行动项 | 预期效果 | 截止日期 |",
            "|--------|--------|---------|---------|",
            "| 高 | (填写) | (填写) | (填写) |",
            "| 中 | (填写) | (填写) | (填写) |",
            "| 低 | (填写) | (填写) | (填写) |",
        ]
    )
    return "\n".join(lines)


def _show_stats(args: dict, store_path: str) -> str:
    """Show experience store statistics."""
    store = _load_store(store_path)

    if not store:
        return "ℹ️ Experience store is empty."

    total = len(store)
    outcomes: dict[str, int] = {}
    skills: dict[str, int] = {}
    total_duration = 0
    duration_count = 0

    for exp in store:
        outcome = exp.get("outcome", "unknown")
        outcomes[outcome] = outcomes.get(outcome, 0) + 1
        skill = exp.get("skill", "unknown")
        skills[skill] = skills.get(skill, 0) + 1
        dur = exp.get("duration", 0)
        if dur:
            total_duration += dur
            duration_count += 1

    avg_duration = total_duration / duration_count if duration_count else 0

    lines = [
        "# 经验库统计",
        "",
        f"**总记录数:** {total}",
        f"**平均耗时:** {avg_duration:.1f}s",
        "",
        "## 结果分布",
        "",
        "| 结果 | 数量 | 占比 |",
        "|------|------|------|",
    ]
    for outcome, count in sorted(outcomes.items(), key=lambda x: -x[1]):
        pct = count / total * 100
        icon = {"success": "✅", "failure": "❌", "partial": "⚠️"}.get(outcome, "❓")
        lines.append(f"| {icon} {outcome} | {count} | {pct:.1f}% |")

    lines.extend(
        ["", "## 技能使用频率", "", "| 技能 | 使用次数 | 占比 |", "|------|---------|------|"]
    )
    for skill, count in sorted(skills.items(), key=lambda x: -x[1]):
        pct = count / total * 100
        lines.append(f"| {skill} | {count} | {pct:.1f}% |")

    return "\n".join(lines)
