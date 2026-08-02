"""data_cleanser - Data cleaning and normalization skill.

Ported and adapted from community data-cleansing patterns and
the csv-data-summarizer's data quality detection.

Provides automated data cleaning: missing value handling, duplicate
removal, type coercion, outlier treatment, and data normalization.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

skill_meta = {
    "name": "data_cleanser",
    "description": "Data cleaning: missing values, duplicates, type coercion, normalization, outlier treatment",
    "category": "data",
    "version": "1.0.0",
    "source": "adapted from community data-cleansing patterns + csv-data-summarizer",
    "license": "MIT",
}


async def execute(args: dict, context: dict) -> str:
    """Clean a dataset and produce a cleaning report.

    Args:
      - file_path (str): Path to CSV/JSON file (required)
      - output_path (str): Where to save cleaned data (default: alongside original)
      - strategies (dict): Column-specific cleaning strategies, e.g. {"col": "mean_fill"}
      - drop_duplicates (bool): Remove duplicate rows (default True)
      - drop_empty_rows (bool): Remove rows where all values are empty (default True)
      - normalize_text (bool): Strip whitespace, normalize case for strings (default True)
      - fix_types (bool): Auto-detect and convert numeric/date columns (default True)
      - handle_outliers (str): "remove" | "cap" | "keep" (default "keep")
      - output_format (str): "markdown" | "json" (default "markdown")

    Returns:
        Cleaning report with before/after statistics.
    """
    file_path = args.get("file_path", "").strip()
    if not file_path:
        return "❌ No file_path provided."

    path = Path(file_path)
    if not path.exists():
        return f"❌ File not found: {file_path}"

    logger = context.get("logger")
    if logger:
        logger.info("data_cleanser: file=%s", file_path)

    data = _load_data(path)
    if not data:
        return "❌ Could not load data."

    original_count = len(data)
    operations = _run_cleaning_steps(data, args)

    output_path = args.get("output_path", str(path.parent / f"{path.stem}_cleaned{path.suffix}"))
    _save_data(data, output_path)

    report = _build_report(path, original_count, data, operations, output_path)

    if args.get("output_format") == "json":
        return json.dumps(report, ensure_ascii=False, indent=2, default=str)
    return _format_report(report)


def _run_cleaning_steps(data: list[dict], args: dict) -> list[dict[str, Any]]:
    operations: list[dict[str, Any]] = []

    if args.get("drop_empty_rows", True):
        op = _drop_empty_rows(data)
        if op:
            operations.append(op)

    if args.get("normalize_text", True):
        op = _normalize_text(data)
        if op:
            operations.append(op)

    if args.get("fix_types", True):
        type_fixes = _fix_types(data)
        if type_fixes:
            operations.append({"step": "fix_types", "conversions": type_fixes})

    if args.get("drop_duplicates", True):
        op = _drop_duplicates(data)
        if op:
            operations.append(op)

    strategies = args.get("strategies", {})
    if strategies:
        operations.extend(_apply_strategies(data, strategies))

    outlier_strategy = args.get("handle_outliers", "keep")
    if outlier_strategy != "keep":
        outlier_results = _handle_outliers(data, outlier_strategy)
        if outlier_results:
            operations.append(
                {
                    "step": "handle_outliers",
                    "strategy": outlier_strategy,
                    "details": outlier_results,
                }
            )
    return operations


def _drop_empty_rows(data: list[dict]) -> dict[str, Any] | None:
    before = len(data)
    data[:] = [
        row
        for row in data
        if any(v not in ("", None, "NA", "N/A", "null", "None") for v in row.values())
    ]
    removed = before - len(data)
    return {"step": "drop_empty_rows", "removed": removed} if removed else None


def _normalize_text(data: list[dict]) -> dict[str, Any] | None:
    fixed = 0
    for row in data:
        for key, val in row.items():
            if isinstance(val, str):
                new_val = val.strip()
                if new_val != val:
                    fixed += 1
                row[key] = new_val
    return {"step": "normalize_text", "fixed": fixed} if fixed else None


def _drop_duplicates(data: list[dict]) -> dict[str, Any] | None:
    before = len(data)
    seen: set[str] = set()
    deduped: list[dict] = []
    for row in data:
        key = json.dumps(row, sort_keys=True, default=str)
        if key not in seen:
            seen.add(key)
            deduped.append(row)
    data[:] = deduped
    removed = before - len(data)
    return {"step": "drop_duplicates", "removed": removed} if removed else None


def _build_report(
    path: Path,
    original_count: int,
    data: list[dict],
    operations: list[dict[str, Any]],
    output_path: str,
) -> dict[str, Any]:
    final_count = len(data)
    return {
        "file": path.name,
        "original_rows": original_count,
        "cleaned_rows": final_count,
        "rows_removed": original_count - final_count,
        "operations": operations,
        "output_file": output_path,
    }


def _load_data(path: Path) -> list[dict[str, str]]:
    suffix = path.suffix.lower()
    if suffix == ".json":
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, list):
            return raw
        if isinstance(raw, dict) and "data" in raw:
            return raw["data"]
        return [raw]
    else:
        with open(path, encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))


def _save_data(data: list[dict], output_path: str) -> None:
    if not data:
        return
    path = Path(output_path)
    if path.suffix.lower() == ".json":
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, default=str)
    else:
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=data[0].keys())
            writer.writeheader()
            writer.writerows(data)


def _fix_types(data: list[dict]) -> dict[str, str]:
    """Auto-detect and convert numeric columns."""
    if not data:
        return {}
    conversions: dict[str, str] = {}
    columns = list(data[0].keys())

    for col in columns:
        values = [row.get(col, "") for row in data if row.get(col, "") not in ("", None, "NA")]
        if not values:
            continue
        # Check if all non-empty values are numeric
        numeric_count = 0
        for v in values:
            try:
                float(str(v).replace(",", "").replace("¥", "").replace("$", "").strip())
                numeric_count += 1
            except (ValueError, TypeError):
                break
        if numeric_count == len(values) and numeric_count > 0:
            for row in data:
                val = row.get(col, "")
                if val not in ("", None, "NA"):
                    try:
                        num = float(
                            str(val).replace(",", "").replace("¥", "").replace("$", "").strip()
                        )
                        row[col] = str(int(num)) if num == int(num) else str(num)
                    except (ValueError, TypeError):
                        pass
            conversions[col] = "string→numeric"
    return conversions


def _apply_strategies(data: list[dict], strategies: dict[str, str]) -> list[dict[str, Any]]:
    """Apply column-specific cleaning strategies."""
    results: list[dict[str, Any]] = []
    for col, strategy in strategies.items():
        handler = _STRATEGY_HANDLERS.get(strategy)
        if handler is None:
            continue
        res = handler(data, col)
        if res:
            results.append(res)
    return results


def _strategy_mean_fill(data: list[dict], col: str) -> dict[str, Any] | None:
    values = [_safe_float(row.get(col, "")) for row in data]
    valid = [v for v in values if v is not None]
    if not valid:
        return None
    mean = sum(valid) / len(valid)
    filled = 0
    for i, v in enumerate(values):
        if v is None:
            data[i][col] = str(round(mean, 4))
            filled += 1
    if not filled:
        return None
    return {"column": col, "strategy": "mean_fill", "filled": filled, "value": round(mean, 4)}


def _strategy_median_fill(data: list[dict], col: str) -> dict[str, Any] | None:
    values = [_safe_float(row.get(col, "")) for row in data]
    valid = sorted([v for v in values if v is not None])
    if not valid:
        return None
    median = valid[len(valid) // 2]
    filled = 0
    for i, v in enumerate(values):
        if v is None:
            data[i][col] = str(median)
            filled += 1
    if not filled:
        return None
    return {"column": col, "strategy": "median_fill", "filled": filled}


def _strategy_mode_fill(data: list[dict], col: str) -> dict[str, Any] | None:
    values = [row.get(col, "") for row in data]
    non_empty = [v for v in values if v not in ("", None)]
    if not non_empty:
        return None
    freq: dict[str, int] = {}
    for v in non_empty:
        freq[str(v)] = freq.get(str(v), 0) + 1
    mode = max(freq, key=freq.get)
    filled = 0
    for i, v in enumerate(values):
        if v in ("", None):
            data[i][col] = mode
            filled += 1
    if not filled:
        return None
    return {"column": col, "strategy": "mode_fill", "filled": filled, "value": mode}


def _strategy_drop(data: list[dict], col: str) -> dict[str, Any] | None:
    before = len(data)
    data[:] = [row for row in data if row.get(col, "") not in ("", None, "NA")]
    removed = before - len(data)
    if not removed:
        return None
    return {"column": col, "strategy": "drop", "removed": removed}


def _strategy_forward_fill(data: list[dict], col: str) -> dict[str, Any] | None:
    last_val = ""
    filled = 0
    for row in data:
        val = row.get(col, "")
        if val in ("", None, "NA"):
            if last_val:
                row[col] = last_val
                filled += 1
        else:
            last_val = val
    if not filled:
        return None
    return {"column": col, "strategy": "forward_fill", "filled": filled}


_STRATEGY_HANDLERS = {
    "mean_fill": _strategy_mean_fill,
    "median_fill": _strategy_median_fill,
    "mode_fill": _strategy_mode_fill,
    "drop": _strategy_drop,
    "forward_fill": _strategy_forward_fill,
}


def _handle_outliers(data: list[dict], strategy: str) -> dict[str, Any]:
    """Cap or remove outliers in numeric columns."""
    if not data:
        return {}
    columns = list(data[0].keys())
    capped: dict[str, int] = {}
    removed: dict[str, int] = {}

    for col in columns:
        values = [_safe_float(row.get(col, "")) for row in data]
        valid = [v for v in values if v is not None]
        if len(valid) < 4:
            continue
        sorted_vals = sorted(valid)
        q1 = sorted_vals[len(sorted_vals) // 4]
        q3 = sorted_vals[3 * len(sorted_vals) // 4]
        iqr = q3 - q1
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr

        if strategy == "cap":
            count = 0
            for row in data:
                v = _safe_float(row.get(col, ""))
                if v is not None:
                    if v < lower:
                        row[col] = str(round(lower, 4))
                        count += 1
                    elif v > upper:
                        row[col] = str(round(upper, 4))
                        count += 1
            if count:
                capped[col] = count
        elif strategy == "remove":
            before = len(data)
            data[:] = [
                row
                for row in data
                if _safe_float(row.get(col, "")) is None
                or lower <= _safe_float(row.get(col, "")) <= upper  # type: ignore[operator]
            ]
            removed_count = before - len(data)
            if removed_count:
                removed[col] = removed_count

    return {"capped": capped, "removed": removed} if strategy == "cap" else {"removed": removed}


def _safe_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(str(val).replace(",", "").replace("¥", "").replace("$", "").strip())
    except (ValueError, TypeError):
        return None


def _format_report(report: dict[str, Any]) -> str:
    lines = [
        "# Data Cleaning Report",
        "",
        f"**File:** {report['file']}",
        f"**Original rows:** {report['original_rows']}",
        f"**Cleaned rows:** {report['cleaned_rows']}",
        f"**Rows removed:** {report['rows_removed']}",
        f"**Output:** {report['output_file']}",
        "",
        "## Operations Performed",
        "",
    ]
    if not report["operations"]:
        lines.append("✅ No cleaning operations were needed — data was already clean!")
    else:
        for op in report["operations"]:
            step = op.get("step", "unknown")
            if step == "drop_empty_rows":
                lines.append(f"- 🗑️ **Dropped empty rows:** removed {op['removed']}")
            elif step == "normalize_text":
                lines.append(f"- ✏️ **Normalized text:** fixed {op['fixed']} values")
            elif step == "fix_types":
                lines.append(
                    f"- 🔢 **Type conversion:** {', '.join(f'{k} ({v})' for k, v in op['conversions'].items())}"
                )
            elif step == "drop_duplicates":
                lines.append(f"- 🔁 **Removed duplicates:** {op['removed']} rows")
            elif step == "handle_outliers":
                details = op.get("details", {})
                if details.get("capped"):
                    lines.append(f"- 📊 **Outliers capped:** {details['capped']}")
                if details.get("removed"):
                    lines.append(f"- 📊 **Outlier rows removed:** {details['removed']}")
            else:
                lines.append(f"- 🔧 **{step}:** {op}")

    lines.extend(["", "*Generated by GleanChwah data_cleanser skill*"])
    return "\n".join(lines)
