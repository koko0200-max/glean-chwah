"""log_analyzer - Parse log files, extract anomalies, and aggregate statistics."""

from __future__ import annotations

import os
import re
from collections import Counter
from typing import Any

skill_meta = {
    "name": "log_analyzer",
    "description": "Parse log files, extract anomalies, and aggregate statistics",
    "category": "developer",
    "version": "1.0.0",
}


async def execute(args: dict, context: dict) -> str:
    """Analyze log files.

    Actions:
      - stats: Get line counts, error/warning/info counts
      - errors: Extract error lines
      - filter: Filter log lines by level, pattern, or time range
      - top: Show most frequent log patterns
      - anomalies: Detect anomalies (high error rate, unusual patterns)
      - summary: Comprehensive log summary

    Args:
      - path (str): Path to log file (required)
      - pattern (str): Regex pattern to filter lines
      - level (str): Log level filter: ERROR, WARN, INFO, DEBUG
      - limit (int): Max lines to return (default 50)
      - time_range (str): "last_hour", "today", "last_24h"
      - top_n (int): Number of top patterns (default 10)
    """
    path = args.get("path", "")
    action = args.get("action", "summary")
    logger = context.get("logger")

    if not path or not os.path.exists(path):
        return f"❌ Log file not found: {path}"

    if logger:
        logger.debug("log_analyzer: action=%s path=%s", action, path)

    try:
        file_size = os.path.getsize(path)
        if file_size > 50 * 1024 * 1024:  # 50MB limit
            return f"❌ File too large ({_fmt_size(file_size)}). Max 50MB. Use a tool like grep."

        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()

        if not lines:
            return "📝 Log file is empty."

        if action == "stats":
            return _log_stats(lines, path, logger)
        elif action == "errors":
            return _extract_level(lines, "ERROR", args.get("limit", 50), logger)
        elif action == "filter":
            return _filter_log(lines, args, logger)
        elif action == "top":
            return _top_patterns(lines, int(args.get("top_n", 10)), logger)
        elif action == "anomalies":
            return _detect_anomalies(lines, logger)
        elif action == "summary":
            return _log_summary(lines, path, logger)
        else:
            return f"❌ Unknown action '{action}'"

    except Exception as e:
        return f"❌ log_analyzer error: {e}"


_LOG_LEVEL_RE = re.compile(
    r"\b(ERROR|WARN(?:ING)?|INFO|DEBUG|TRACE|FATAL|CRITICAL)\b", re.IGNORECASE
)
_TIMESTAMP_RE = re.compile(
    r"\d{4}[-/]\d{2}[-/]\d{2}[T ]\d{2}:\d{2}:\d{2}",
)


def _normalize_level(level: str) -> str:
    level = level.upper()
    if level == "WARNING":
        return "WARN"
    if level in ("FATAL", "CRITICAL"):
        return "ERROR"
    return level


def _log_stats(lines: list[str], path: str, logger: Any) -> str:
    total = len(lines)
    level_counts: Counter = Counter()
    for line in lines:
        matches = _LOG_LEVEL_RE.findall(line)
        for m in matches:
            level_counts[_normalize_level(m)] += 1

    # If no levels found, count by common log level prefixes
    if not level_counts:
        for line in lines:
            for level in ["ERROR", "WARN", "INFO", "DEBUG"]:
                if _LOG_LEVEL_RE.search(line):
                    level_counts[_normalize_level(level)] += 1
                    break

    result = [f"📊 Log Stats: {path}", f"   Total lines: {total}", ""]
    for level in ["ERROR", "WARN", "INFO", "DEBUG"]:
        count = level_counts.get(level, 0)
        if count > 0:
            pct = count / total * 100
            bar = "█" * int(pct / 5) + "░" * (20 - int(pct / 5))
            result.append(f"   {level:5s}: {count:6d} ({pct:5.1f}%) {bar}")

    return "\n".join(result)


def _extract_level(lines: list[str], level: str, limit: int, logger: Any) -> str:
    matched = [
        line
        for line in lines
        if (m := _LOG_LEVEL_RE.search(line)) and _normalize_level(m.group(1)) == level
    ]

    if not matched:
        return f"🔍 No {level} lines found."

    result = [f"🔍 {level} entries ({len(matched)} total, showing {min(limit, len(matched))}):"]
    for line in matched[:limit]:
        line = line.rstrip()
        # Truncate long lines
        if len(line) > 500:
            line = line[:500] + "..."
        result.append(f"  {line}")

    return "\n".join(result)


def _filter_log(lines: list[str], args: dict, logger: Any) -> str:
    pattern = args.get("pattern", "")
    level = args.get("level", "")
    limit = int(args.get("limit", 50))

    matched = list(lines)

    if pattern:
        try:
            compiled = re.compile(pattern, re.IGNORECASE)
            matched = [line for line in matched if compiled.search(line)]
        except re.error as e:
            return f"❌ Invalid regex pattern: {e}"

    if level:
        level_upper = level.upper()
        matched = [
            line
            for line in matched
            if (m := _LOG_LEVEL_RE.search(line)) and _normalize_level(m.group(1)) == level_upper
        ]

    if not matched:
        return "🔍 No matching lines found."

    result = [f"🔍 Filtered: {len(matched)} match(es), showing {min(limit, len(matched))}:"]
    for line in matched[:limit]:
        line = line.rstrip()
        if len(line) > 500:
            line = line[:500] + "..."
        result.append(f"  {line}")

    return "\n".join(result)


def _top_patterns(lines: list[str], top_n: int, logger: Any) -> str:
    """Find most frequent line patterns by normalizing timestamps and numbers."""
    normalized: Counter = Counter()
    for line in lines:
        # Normalize timestamps
        normalized_line = _TIMESTAMP_RE.sub("<TIMESTAMP>", line)
        # Normalize IPs
        normalized_line = re.sub(r"\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}", "<IP>", normalized_line)
        # Normalize numbers
        normalized_line = re.sub(r"\b\d{4,}\b", "<NUM>", normalized_line)
        normalized_line = normalized_line.strip()

        if normalized_line:
            normalized[normalized_line] += 1

    most_common = normalized.most_common(top_n)

    if not most_common:
        return "📊 No patterns found."

    total = len(lines)
    result = [f"📊 Top {top_n} log patterns:"]
    for i, (pattern, count) in enumerate(most_common, 1):
        pct = count / total * 100
        pattern_short = pattern[:100] + "..." if len(pattern) > 100 else pattern
        result.append(f"\n  {i}. [{count}x, {pct:.1f}%] {pattern_short}")

    return "\n".join(result)


def _detect_anomalies(lines: list[str], logger: Any) -> str:
    """Detect unusual patterns in logs."""
    block_size, error_rates, avg_error_rate = _compute_error_rates(lines)
    anomalies = _detect_high_error_blocks(error_rates, block_size, len(lines), avg_error_rate)
    anomalies.extend(_detect_stack_trace_anomaly(lines))
    anomalies.extend(_detect_repeated_lines(lines))
    if not anomalies:
        return "✅ No anomalies detected in this log."
    result = ["🔍 Anomaly Detection Results:", ""]
    result.extend(anomalies)
    result.append(f"\n📊 Stats: {len(lines)} lines, {avg_error_rate:.1%} avg error rate")
    return "\n".join(result)


def _compute_error_rates(lines: list[str]) -> tuple[int, list[float], float]:
    block_size = max(10, len(lines) // 100)
    blocks = [lines[i : i + block_size] for i in range(0, len(lines), block_size)]
    error_rates: list[float] = []
    for block in blocks:
        error_count = sum(
            1
            for line in block
            if "ERROR" in line
            or "FATAL" in line
            or "CRITICAL" in line
            or "Exception" in line
            or "Traceback" in line
        )
        error_rates.append(error_count / len(block) if block else 0)
    avg_error_rate = sum(error_rates) / len(error_rates) if error_rates else 0
    return block_size, error_rates, avg_error_rate


def _detect_high_error_blocks(
    error_rates: list[float], block_size: int, total_lines: int, avg_error_rate: float
) -> list[str]:
    anomalies: list[str] = []
    for i, rate in enumerate(error_rates):
        if rate > avg_error_rate * 3 and rate > 0.1:
            start = i * block_size
            end = min((i + 1) * block_size, total_lines)
            anomalies.append(
                f"⚠️ High error rate at lines {start}-{end}: {rate:.0%} errors (avg: {avg_error_rate:.1%})"
            )
    return anomalies


def _detect_stack_trace_anomaly(lines: list[str]) -> list[str]:
    trace_count = sum(
        1 for line in lines if "Traceback" in line or ("at " in line and "Error" in line)
    )
    if trace_count > len(lines) * 0.05:
        return [f"⚠️ High stack trace count: {trace_count} traces"]
    return []


def _detect_repeated_lines(lines: list[str]) -> list[str]:
    line_counts = Counter(line.strip() for line in lines if line.strip())
    anomalies: list[str] = []
    for line_text, count in line_counts.most_common(5):
        if count > len(lines) * 0.2 and count > 5:
            anomalies.append(f"⚠️ Repeated line ({count}x): {line_text[:80]}")
    return anomalies


def _log_summary(lines: list[str], path: str, logger: Any) -> str:
    """Comprehensive log summary."""
    parts = [
        f"📋 Log Summary: {path}",
        "",
        _log_stats(lines, path, logger),
        "",
    ]

    # Error sample
    errors = [
        line
        for line in lines
        if "ERROR" in line or "FATAL" in line or "CRITICAL" in line or "Exception" in line
    ]
    if errors:
        parts.append(f"🔴 Errors ({len(errors)} total, showing first 5):")
        for e in errors[:5]:
            parts.append(f"  {e[:200].rstrip()}")
        parts.append("")

    # Top patterns
    parts.append(_top_patterns(lines, 5, logger))

    # Anomalies
    anomalies_text = _detect_anomalies(lines, logger)
    if "No anomalies" not in anomalies_text:
        parts.append("")
        parts.append(anomalies_text)

    return "\n".join(parts)


def _fmt_size(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"
