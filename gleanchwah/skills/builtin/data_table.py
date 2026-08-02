"""data_table - Read, filter, sort, aggregate, and export CSV/Excel data."""

from __future__ import annotations

import csv
import os
from pathlib import Path
from typing import Any, cast

skill_meta = {
    "name": "data_table",
    "description": "Read, filter, sort, aggregate, and export CSV/Excel data",
    "category": "data",
    "version": "1.0.0",
}


async def execute(args: dict, context: dict) -> str:
    """Process tabular data (CSV/Excel).

    Actions:
      - read: Read and display a table (with optional row limit)
      - filter_rows: Filter rows by column value condition
      - sort: Sort by column(s)
      - aggregate: Group by column and compute aggregates
      - export: Export to a different format (csv ↔ xlsx)

    Args:
      - path (str): File path
      - action (str): Operation
      - columns (list): Column names or indices
      - condition (dict): Filter condition e.g. {"column": "age", "op": ">", "value": 30}
      - sort_by (str): Column to sort by
      - sort_order (str): "asc" or "desc"
      - group_by (str): Column to group by
      - agg_column (str): Column to aggregate
      - agg_func (str): "sum", "mean", "count", "min", "max"
      - limit (int): Max rows to display (default 50)
      - export_format (str): "csv" or "xlsx"
      - export_path (str): Output file path
    """
    action = args.get("action", "read")
    path = args.get("path", "")
    logger = context.get("logger")

    if logger:
        logger.debug("data_table: action=%s path=%s", action, path)

    try:
        if action in ("read", "filter_rows", "sort", "aggregate"):
            return _process_table(path, action, args, logger)
        elif action == "export":
            return _export_table(path, args, logger)
        else:
            return f"❌ Unknown action '{action}'"
    except Exception as e:
        return f"❌ data_table error: {e}"


def _load_table(path: str, logger: Any) -> tuple[list[str], list[dict[str, str]]]:
    """Load CSV/Excel and return (headers, rows_as_dicts)."""
    ext = Path(path).suffix.lower()

    if ext == ".csv":
        with open(path, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            headers = list(reader.fieldnames or [])
            rows = cast(list[dict[str, str]], list(reader))
        return headers, rows

    elif ext in (".xlsx", ".xls"):
        try:
            import openpyxl
        except ImportError:
            raise ImportError("openpyxl not installed. Run: pip install openpyxl") from None

        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        if ws is None:
            return [], []

        headers = [str(cell.value or "") for cell in next(ws.iter_rows(min_row=1, max_row=1))]
        rows = []
        for row in ws.iter_rows(min_row=2, values_only=True):
            row_dict = {}
            for i, val in enumerate(row):
                if i < len(headers):
                    row_dict[headers[i]] = str(val) if val is not None else ""
            rows.append(row_dict)

        wb.close()
        return headers, rows

    else:
        raise ValueError(f"Unsupported format: {ext}")


def _format_table(headers: list[str], rows: list[dict[str, str]], limit: int = 50) -> str:
    """Format table as markdown."""
    display = rows[:limit]
    if not display:
        return "📊 Table is empty."

    # Calculate column widths
    col_widths = {h: len(str(h)) for h in headers}
    for row in display:
        for h in headers:
            val = str(row.get(h, ""))
            col_widths[h] = max(col_widths[h], len(val))

    # Build header
    header_line = " | ".join(h.ljust(col_widths[h]) for h in headers)
    separator = "-+-".join("-" * col_widths[h] for h in headers)
    lines = [f"| {header_line} |", f"| {separator} |"]

    for row in display:
        line = " | ".join(str(row.get(h, "")).ljust(col_widths[h]) for h in headers)
        lines.append(f"| {line} |")

    summary = f"\n\n📊 {len(display)} of {len(rows)} rows, {len(headers)} columns"
    if len(rows) > limit:
        summary += f" (showing first {limit})"

    return "\n".join(lines) + summary


def _resolve_path(path: str) -> str:
    """Resolve a file path: if not absolute, search in uploads dir and CWD."""
    if os.path.isabs(path) and os.path.exists(path):
        return path
    if os.path.exists(path):
        return path
    upload_dir = os.environ.get("GLEANCHWAH_UPLOAD_DIR", "") or str(
        Path.home() / ".gleanchwah" / "uploads"
    )
    candidates = [
        os.path.join(upload_dir, path),
        os.path.join(os.getcwd(), path),
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return path


def _filter_rows(headers: list[str], rows: list[dict], args: dict, limit: int) -> str:
    condition = args.get("condition", {})
    col = condition.get("column", "")
    op = condition.get("op", "==")
    val = condition.get("value", "")
    if not col:
        return "❌ 'column' required in condition"
    filtered = []
    for row in rows:
        cell = row.get(col, "")
        try:
            match = _compare(cell, op, val)
        except (ValueError, TypeError):
            match = str(cell) == str(val)
        if match:
            filtered.append(row)
    return (
        _format_table(headers, filtered, limit)
        + f"\n\nFilter: {col} {op} {val} → {len(filtered)} matches"
    )


def _sort_rows(headers: list[str], rows: list[dict], args: dict, limit: int) -> str:
    sort_by = args.get("sort_by", "")
    order = args.get("sort_order", "asc")
    if not sort_by:
        return "❌ 'sort_by' required"
    try:
        reverse = order.lower() != "asc"
        sorted_rows = sorted(rows, key=lambda r: _sort_key(r.get(sort_by, "")), reverse=reverse)
    except Exception as e:
        return f"❌ Sort error: {e}"
    return _format_table(headers, sorted_rows, limit)


def _aggregate_rows(rows: list[dict], args: dict, logger: Any) -> str:
    group_by = args.get("group_by", "")
    agg_column = args.get("agg_column", "")
    agg_func = args.get("agg_func", "count")
    if not group_by:
        return "❌ 'group_by' required"
    groups: dict[str, list[float]] = {}
    group_counts: dict[str, int] = {}
    for row in rows:
        key = str(row.get(group_by, ""))
        groups.setdefault(key, [])
        group_counts[key] = group_counts.get(key, 0) + 1
        if agg_column and row.get(agg_column, ""):
            try:
                groups[key].append(float(row[agg_column]))
            except Exception as _exc:
                logger.debug("Non-critical error in data_table", exc_info=True)
    result_headers = [group_by, "count"]
    if agg_column:
        result_headers.append(f"{agg_func}({agg_column})")
    result_rows = []
    for key in sorted(groups.keys()):
        vals = groups[key]
        count = group_counts[key]
        agg_val = _compute_agg(agg_func, vals, count)
        result_rows.append(
            {group_by: key, "count": str(count), f"{agg_func}({agg_column})": agg_val}
        )
    return _format_table(result_headers, result_rows, 100)


def _compute_agg(agg_func: str, vals: list[float], count: int) -> str:
    if agg_func == "count":
        return str(count)
    if not vals:
        return "N/A"
    if agg_func == "sum":
        return f"{sum(vals):.2f}"
    if agg_func == "mean":
        return f"{sum(vals) / len(vals):.2f}"
    if agg_func == "min":
        return f"{min(vals):.2f}"
    if agg_func == "max":
        return f"{max(vals):.2f}"
    return str(count)


_TABLE_ACTIONS = {
    "filter_rows": _filter_rows,
    "sort": _sort_rows,
    "aggregate": _aggregate_rows,
}


def _process_table(path: str, action: str, args: dict, logger: Any) -> str:
    resolved = _resolve_path(path)
    if not os.path.exists(resolved):
        return f"❌ File not found: {path}"

    try:
        headers, rows = _load_table(resolved, logger)
    except ImportError as e:
        return f"❌ {e}"
    except Exception as e:
        return f"❌ Error loading table: {e}"

    if not headers:
        return "📊 Table is empty or has no headers."

    limit = int(args.get("limit", 50))

    if action == "read":
        return _format_table(headers, rows, limit)

    handler = _TABLE_ACTIONS.get(action)
    if handler is None:
        return f"❌ Unknown action: {action}"
    if action == "aggregate":
        return handler(rows, args, logger)  # type: ignore[no-any-return]
    return handler(headers, rows, args, limit)  # type: ignore[no-any-return]


def _compare(cell: str, op: str, value: str) -> bool:
    """Compare a cell value with an operator."""
    try:
        cell_num_f = float(cell) if cell else 0.0
        val_num_f = float(value) if value else 0.0
    except (ValueError, TypeError):
        cell_num_f = None
        val_num_f = None

    if cell_num_f is not None and val_num_f is not None:
        if op in ("==", "eq", "equals"):
            return cell_num_f == val_num_f
        elif op in ("!=", "neq", "ne"):
            return cell_num_f != val_num_f
        elif op in (">", "gt"):
            return cell_num_f > val_num_f
        elif op in (">=", "gte"):
            return cell_num_f >= val_num_f
        elif op in ("<", "lt"):
            return cell_num_f < val_num_f
        elif op in ("<=", "lte"):
            return cell_num_f <= val_num_f

    if op in ("==", "eq", "equals"):
        return cell == value
    elif op in ("!=", "neq", "ne"):
        return cell != value
    elif op in (">", "gt", ">=", "gte", "<", "lt", "<=", "lte"):
        return False
    elif op in ("contains", "like"):
        return str(value).lower() in str(cell).lower()
    else:
        raise ValueError(f"Unknown operator: {op}")


def _sort_key(val: str) -> Any:
    try:
        return float(val)
    except (ValueError, TypeError):
        return val.lower()


def _export_table(path: str, args: dict, logger: Any) -> str:
    resolved = _resolve_path(path)
    if not os.path.exists(resolved):
        return f"❌ File not found: {path}"

    export_format = args.get("export_format", "csv")
    export_path = args.get("export_path", "")

    try:
        headers, rows = _load_table(resolved, logger)
    except ImportError as e:
        return f"❌ {e}"
    except Exception as e:
        return f"❌ Error loading: {e}"

    _ext = Path(path).suffix.lower()
    target_ext = f".{export_format.lower().replace('xlsx', 'xlsx').replace('csv', 'csv')}"

    if not export_path:
        export_path = str(Path(path).parent / f"{Path(path).stem}_export{target_ext}")

    try:
        if export_format == "csv":
            with open(export_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=headers)
                writer.writeheader()
                writer.writerows(rows)
        elif export_format == "xlsx":
            import openpyxl

            wb = openpyxl.Workbook()
            ws = wb.active
            ws.append(headers)
            for row in rows:
                ws.append([row.get(h, "") for h in headers])
            wb.save(export_path)
        else:
            return f"❌ Unsupported export format: {export_format}"

        return f"✅ Exported {len(rows)} rows to {export_path}"
    except Exception as e:
        return f"❌ Export error: {e}"
