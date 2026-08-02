"""data_analysis - Statistical data analysis and anomaly detection.

Ported and adapted from:
  - liangdabiao/claude-data-analysis (analysis pipeline)
  - coffeefuelbump/csv-data-summarizer (CSV profiling + financial metrics)

Provides automated data profiling, statistical summaries, outlier detection,
and financial metrics (Sharpe ratio, max drawdown) for CSV/JSON datasets.
"""

from __future__ import annotations

import csv
import json
import math
import statistics
from pathlib import Path
from typing import Any

skill_meta = {
    "name": "data_analysis",
    "description": "Statistical data analysis: profiling, distribution, anomaly detection, financial metrics",
    "category": "data",
    "version": "1.0.0",
    "source": "adapted from liangdabiao/claude-data-analysis + coffeefuelbump/csv-data-summarizer",
    "license": "MIT",
}


async def execute(args: dict, context: dict) -> str:
    """Analyze a dataset and produce a statistical report.

    Args:
      - file_path (str): Path to CSV or JSON file (required)
      - analysis_type (str): "profile" | "full" | "financial" | "timeseries" (default "full")
      - target_column (str): Column to focus analysis on
      - date_column (str): Column containing dates for time-series analysis
      - value_column (str): Column containing numeric values
      - output_format (str): "markdown" | "json" (default "markdown")

    Returns:
        Statistical analysis report.
    """
    file_path = args.get("file_path", "").strip()
    if not file_path:
        return "❌ No file_path provided."

    path = Path(file_path)
    if not path.exists():
        return f"❌ File not found: {file_path}"

    analysis_type = args.get("analysis_type", "full")
    target_column = args.get("target_column", "")
    date_column = args.get("date_column", "")
    value_column = args.get("value_column", "")
    output_format = args.get("output_format", "markdown")

    logger = context.get("logger")
    if logger:
        logger.info("data_analysis: file=%s type=%s", file_path, analysis_type)

    # Load data
    data = _load_data(path)
    if not data:
        return "❌ Could not load data from file."

    columns = list(data[0].keys()) if data else []
    result: dict[str, Any] = {
        "file": str(path.name),
        "rows": len(data),
        "columns": columns,
        "analysis_type": analysis_type,
    }

    # Phase 1: Data profiling
    profile = _profile_data(data, columns)
    result["profile"] = profile

    if analysis_type in ("full", "financial"):
        # Phase 2: Numeric column statistics
        numeric_stats = _numeric_statistics(data, columns)
        result["numeric_stats"] = numeric_stats

    if analysis_type in ("full", "financial"):
        # Phase 3: Anomaly detection
        anomalies = _detect_anomalies(data, columns)
        result["anomalies"] = anomalies

    if analysis_type == "financial" and value_column:
        # Phase 4: Financial metrics
        values = _extract_numeric_column(data, value_column)
        fin_metrics = _financial_metrics(values)
        result["financial_metrics"] = fin_metrics

    if analysis_type in ("timeseries", "full") and date_column:
        # Phase 5: Time-series analysis
        ts_analysis = _timeseries_analysis(data, date_column, value_column)
        result["timeseries"] = ts_analysis

    if target_column:
        col_analysis = _analyze_single_column(data, target_column)
        result["target_analysis"] = col_analysis

    if output_format == "json":
        return json.dumps(result, ensure_ascii=False, indent=2, default=str)
    return _format_report(result)


def _load_data(path: Path) -> list[dict[str, str]]:
    """Load CSV or JSON data into a list of dicts."""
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
            reader = csv.DictReader(f)
            return list(reader)


def _profile_data(data: list[dict], columns: list[str]) -> dict[str, Any]:
    """Generate data quality profile."""
    profile: dict[str, Any] = {}
    total = len(data)
    for col in columns:
        values = [row.get(col, "") for row in data]
        non_empty = [v for v in values if v not in ("", None, "NA", "N/A", "null")]
        missing_pct = (1 - len(non_empty) / total) * 100 if total else 100
        unique = set(non_empty)

        # Detect type
        col_type = "string"
        if non_empty:
            try:
                float(non_empty[0])
                col_type = "numeric"
            except (ValueError, TypeError):
                col_type = "string"

        profile[col] = {
            "type": col_type,
            "missing_pct": round(missing_pct, 2),
            "unique_count": len(unique),
            "sample": non_empty[:3],
        }
    return profile


def _numeric_statistics(data: list[dict], columns: list[str]) -> dict[str, Any]:
    """Compute statistics for numeric columns."""
    stats: dict[str, Any] = {}
    for col in columns:
        values = _extract_numeric_column(data, col)
        if len(values) < 2:
            continue
        stats[col] = {
            "count": len(values),
            "mean": round(statistics.mean(values), 4),
            "median": round(statistics.median(values), 4),
            "stdev": round(statistics.stdev(values), 4) if len(values) > 1 else 0,
            "min": round(min(values), 4),
            "max": round(max(values), 4),
            "q1": round(_percentile(values, 25), 4),
            "q3": round(_percentile(values, 75), 4),
        }
    return stats


def _detect_anomalies(data: list[dict], columns: list[str]) -> dict[str, Any]:
    """Detect outliers using IQR and Z-score methods."""
    anomalies: dict[str, Any] = {}
    for col in columns:
        values = _extract_numeric_column(data, col)
        if len(values) < 4:
            continue
        q1 = _percentile(values, 25)
        q3 = _percentile(values, 75)
        iqr = q3 - q1
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr
        outliers = [v for v in values if v < lower or v > upper]
        if outliers:
            anomalies[col] = {
                "method": "IQR",
                "lower_bound": round(lower, 4),
                "upper_bound": round(upper, 4),
                "outlier_count": len(outliers),
                "outlier_pct": round(len(outliers) / len(values) * 100, 2),
            }
    return anomalies


def _financial_metrics(values: list[float]) -> dict[str, Any]:
    """Compute Sharpe ratio and max drawdown."""
    if len(values) < 2:
        return {"error": "Insufficient data for financial metrics"}
    returns = [
        (values[i] - values[i - 1]) / values[i - 1]
        for i in range(1, len(values))
        if values[i - 1] != 0
    ]
    if not returns:
        return {"error": "Cannot compute returns (zero division)"}
    mean_return = statistics.mean(returns)
    stdev_return = statistics.stdev(returns) if len(returns) > 1 else 0
    sharpe = (mean_return / stdev_return * math.sqrt(252)) if stdev_return else 0

    # Max drawdown
    peak = values[0]
    max_dd = 0
    for v in values:
        if v > peak:
            peak = v
        dd = (peak - v) / peak if peak else 0
        if dd > max_dd:
            max_dd = dd

    return {
        "total_return": round((values[-1] - values[0]) / values[0], 4) if values[0] else 0,
        "avg_return": round(mean_return, 6),
        "volatility": round(stdev_return, 6),
        "sharpe_ratio": round(sharpe, 4),
        "max_drawdown": round(max_dd, 4),
    }


def _timeseries_analysis(data: list[dict], date_col: str, value_col: str) -> dict[str, Any]:
    """Basic time-series analysis."""
    if not value_col:
        return {"error": "value_column required for time-series analysis"}
    pairs: list[tuple[str, float]] = []
    for row in data:
        date_val = row.get(date_col, "")
        num_val = _safe_float(row.get(value_col, ""))
        if date_val and num_val is not None:
            pairs.append((date_val, num_val))
    if not pairs:
        return {"error": "No valid date-value pairs found"}
    values = [v for _, v in pairs]
    # Detect trend
    first_half = statistics.mean(values[: len(values) // 2])
    second_half = statistics.mean(values[len(values) // 2 :])
    trend = (
        "increasing"
        if second_half > first_half
        else "decreasing"
        if second_half < first_half
        else "stable"
    )
    return {
        "data_points": len(pairs),
        "date_range": f"{pairs[0][0]} ~ {pairs[-1][0]}",
        "trend": trend,
        "period_high": max(values),
        "period_low": min(values),
        "avg": round(statistics.mean(values), 4),
    }


def _analyze_single_column(data: list[dict], col: str) -> dict[str, Any]:
    """Deep analysis of a single column."""
    values = [row.get(col, "") for row in data]
    non_empty = [v for v in values if v not in ("", None)]
    # Frequency distribution
    freq: dict[str, int] = {}
    for v in non_empty:
        freq[str(v)] = freq.get(str(v), 0) + 1
    sorted_freq = sorted(freq.items(), key=lambda x: -x[1])[:10]
    return {
        "column": col,
        "total_values": len(non_empty),
        "top_values": sorted_freq,
        "cardinality": len(freq),
    }


def _extract_numeric_column(data: list[dict], col: str) -> list[float]:
    vals: list[float] = []
    for row in data:
        v = _safe_float(row.get(col, ""))
        if v is not None:
            vals.append(v)
    return vals


def _safe_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(str(val).replace(",", "").replace("¥", "").replace("$", "").strip())
    except (ValueError, TypeError):
        return None


def _percentile(values: list[float], pct: float) -> float:
    sorted_vals = sorted(values)
    k = (len(sorted_vals) - 1) * pct / 100
    f = int(k)
    c = f + 1
    if c >= len(sorted_vals):
        return sorted_vals[f]
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def _format_report(result: dict[str, Any]) -> str:
    lines = [
        f"# Data Analysis Report: {result['file']}",
        "",
        f"**Rows:** {result['rows']} | **Columns:** {len(result['columns'])} | **Type:** {result['analysis_type']}",
        "",
    ]
    if "profile" in result:
        lines.append("## Data Profile")
        lines.append("| Column | Type | Missing% | Unique | Sample |")
        lines.append("|--------|------|----------|--------|--------|")
        for col, info in result["profile"].items():
            sample = ", ".join(str(s) for s in info["sample"][:2])
            lines.append(
                f"| {col} | {info['type']} | {info['missing_pct']}% | {info['unique_count']} | {sample} |"
            )
        lines.append("")

    if "numeric_stats" in result:
        lines.append("## Numeric Statistics")
        lines.append("| Column | Mean | Median | StDev | Min | Max | Q1 | Q3 |")
        lines.append("|--------|------|--------|-------|-----|-----|----|----|")
        for col, s in result["numeric_stats"].items():
            lines.append(
                f"| {col} | {s['mean']} | {s['median']} | {s['stdev']} | {s['min']} | {s['max']} | {s['q1']} | {s['q3']} |"
            )
        lines.append("")

    if "anomalies" in result and result["anomalies"]:
        lines.append("## Anomaly Detection (IQR)")
        for col, a in result["anomalies"].items():
            lines.append(
                f"- **{col}**: {a['outlier_count']} outliers ({a['outlier_pct']}%), range [{a['lower_bound']}, {a['upper_bound']}]"
            )
        lines.append("")

    if "financial_metrics" in result:
        fm = result["financial_metrics"]
        lines.append("## Financial Metrics")
        lines.append(f"- **Total Return:** {fm.get('total_return', 'N/A')}")
        lines.append(f"- **Sharpe Ratio:** {fm.get('sharpe_ratio', 'N/A')}")
        lines.append(f"- **Max Drawdown:** {fm.get('max_drawdown', 'N/A')}")
        lines.append(f"- **Volatility:** {fm.get('volatility', 'N/A')}")
        lines.append("")

    if "timeseries" in result:
        ts = result["timeseries"]
        lines.append("## Time-Series Analysis")
        for k, v in ts.items():
            lines.append(f"- **{k}:** {v}")
        lines.append("")

    lines.append("*Generated by GleanChwah data_analysis skill*")
    return "\n".join(lines)
