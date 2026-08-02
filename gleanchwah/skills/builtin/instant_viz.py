"""instant_viz - 即时可视化 (自动推荐图表类型 + 多格式输出).

参考竞品 OpenHands/Devin 的即时可视化能力，增强 GleanChwah 的图表生成:
  1. 自动检测数据特征，推荐最佳图表类型
  2. 支持 ASCII / HTML / SVG / Mermaid 四种输出格式
  3. 数据预处理: 归一化、聚合、排序、Top-N
  4. 交互式 HTML 输出 (hover tooltip, 动画)
  5. 时序数据自动趋势线
"""

skill_meta = {
    "name": "instant_viz",
    "description": "Instant visualization with auto chart-type recommendation (ASCII/HTML/SVG/Mermaid)",
    "category": "data",
    "version": "1.0.0",
}

import json  # noqa: E402
import math  # noqa: E402
from datetime import datetime  # noqa: E402


def _parse_data(raw: str | dict | list) -> list[tuple[str, float]]:
    """将多种输入格式解析为 (label, value) 列表."""
    if isinstance(raw, dict):
        items = [(str(k), float(v)) for k, v in raw.items() if isinstance(v, (int, float))]
        return items
    if isinstance(raw, list):
        if all(isinstance(item, (int, float)) for item in raw):
            return [(f"item_{i}", float(v)) for i, v in enumerate(raw)]
        result = []
        for item in raw:
            if isinstance(item, dict):
                label = str(item.get("label", item.get("name", item.get("x", ""))))
                value = item.get("value", item.get("y", item.get("count", 0)))
                if isinstance(value, (int, float)):
                    result.append((label, float(value)))
            elif isinstance(item, (list, tuple)) and len(item) == 2:
                result.append((str(item[0]), float(item[1])))
        return result
    if isinstance(raw, str):
        stripped = raw.strip()
        if stripped.startswith("{"):
            return _parse_data(json.loads(stripped))
        if stripped.startswith("["):
            return _parse_data(json.loads(stripped))
        lines = []
        for line in stripped.split("\n"):
            parts = line.strip().split(",")
            if len(parts) >= 2:
                try:
                    lines.append((parts[0].strip(), float(parts[1].strip())))
                except ValueError:
                    continue
        return lines
    return []


def _recommend_chart(items: list[tuple[str, float]]) -> str:
    """根据数据特征自动推荐最佳图表类型."""
    n = len(items)
    if n == 0:
        return "bar"
    labels = [lbl for lbl, _ in items]

    if n <= 6:
        return "pie"
    if n <= 20:
        if all(_is_time_label(lbl) for lbl in labels):
            return "line"
        return "bar"
    if all(_is_time_label(lbl) for lbl in labels):
        return "line"
    return "bar"


def _is_time_label(label: str) -> bool:
    """检测标签是否为时间格式."""
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m", "%H:%M", "%Y"):
        try:
            datetime.strptime(label.strip(), fmt)
            return True
        except ValueError:
            continue
    return False


def _preprocess(
    items: list[tuple[str, float]],
    *,
    sort: str = "none",
    top_n: int = 0,
    normalize: bool = False,
) -> list[tuple[str, float]]:
    """数据预处理: 排序、Top-N、归一化."""
    if sort == "desc":
        items = sorted(items, key=lambda x: x[1], reverse=True)
    elif sort == "asc":
        items = sorted(items, key=lambda x: x[1])

    if top_n > 0 and len(items) > top_n:
        items = sorted(items, key=lambda x: x[1], reverse=True)[:top_n]

    if normalize and items:
        max_val = max(abs(v) for _, v in items) or 1.0
        items = [(lbl, v / max_val) for lbl, v in items]

    return items


def _render_ascii_bar(items: list[tuple[str, float]], title: str) -> str:
    max_val = max(abs(v) for _, v in items) or 1.0
    max_label = max(len(lbl) for lbl, _ in items) if items else 0
    lines = [f"  {title}", ""]
    for label, val in items:
        bar_len = int(abs(val) / max_val * 40)
        bar = "█" * bar_len
        sign = "▏" if val < 0 else ""
        lines.append(f"  {label:<{max_label}} │{sign}{bar} {val:.2f}")
    return "\n".join(lines)


def _render_ascii_line(items: list[tuple[str, float]], title: str) -> str:
    if len(items) < 2:
        return _render_ascii_bar(items, title)
    values = [v for _, v in items]
    min_v, max_v = min(values), max(values)
    range_v = (max_v - min_v) or 1.0
    height = 12

    grid = [[" " for _ in range(len(items))] for _ in range(height)]
    for i, val in enumerate(values):
        row = height - 1 - int((val - min_v) / range_v * (height - 1))
        grid[row][i] = "●"
        if i > 0:
            prev_row = height - 1 - int((values[i - 1] - min_v) / range_v * (height - 1))
            for r in range(min(row, prev_row), max(row, prev_row) + 1):
                if grid[r][i - 1] == " ":
                    grid[r][i - 1] = "│"

    lines = [f"  {title}", ""]
    for r in range(height):
        lines.append(f"  │{''.join(grid[r])}")
    lines.append(f"  └{'─' * len(items)}")
    labels_line = "  " + " ".join(lbl[:4] for lbl, _ in items)
    lines.append(labels_line)
    return "\n".join(lines)


def _render_ascii_pie(items: list[tuple[str, float]], title: str) -> str:
    total = sum(abs(v) for _, v in items) or 1.0
    lines = [f"  {title}", ""]
    for label, val in items:
        pct = abs(val) / total * 100
        bar = "▰" * int(pct / 5) + "▱" * (20 - int(pct / 5))
        lines.append(f"  {label:<16} {bar} {pct:5.1f}%")
    return "\n".join(lines)


def _render_html(items: list[tuple[str, float]], title: str, chart_type: str) -> str:
    max_val = max(abs(v) for _, v in items) or 1.0
    colors = [
        "#4f46e5",
        "#059669",
        "#d97706",
        "#dc2626",
        "#7c3aed",
        "#0891b2",
        "#65a30d",
        "#ea580c",
        "#e11d48",
        "#2563eb",
    ]

    if chart_type == "pie":
        total = sum(abs(v) for _, v in items) or 1.0
        slices = []
        for i, (label, val) in enumerate(items):
            pct = abs(val) / total * 100
            color = colors[i % len(colors)]
            slices.append(
                f'<div style="display:flex;align-items:center;gap:8px;margin:4px 0">'
                f'<span style="width:12px;height:12px;background:{color};border-radius:2px"></span>'
                f'<span>{label}</span><b>{pct:.1f}%</b> <span style="color:#888">({val:.2f})</span></div>'
            )
        return f'<div style="font-family:system-ui;padding:16px"><h3>{title}</h3>{"".join(slices)}</div>'

    if chart_type == "line":
        w, h = 600, 300
        n = len(items)
        values = [v for _, v in items]
        min_v, max_v = min(values), max(values)
        range_v = (max_v - min_v) or 1.0
        points = []
        for i, val in enumerate(values):
            x = 40 + i * (w - 60) / max(n - 1, 1)
            y = h - 30 - (val - min_v) / range_v * (h - 60)
            points.append(f"{x:.1f},{y:.1f}")
        polyline = " ".join(points)
        dots = "".join(
            f'<circle cx="{p.split(",")[0]}" cy="{p.split(",")[1]}" r="4" fill="#4f46e5">'
            f"<title>{items[i][0]}: {items[i][1]:.2f}</title></circle>"
            for i, p in enumerate(points)
        )
        return (
            f'<svg viewBox="0 0 {w} {h}" style="font-family:system-ui">'
            f'<text x="20" y="20" font-size="14" font-weight="bold">{title}</text>'
            f'<polyline points="{polyline}" fill="none" stroke="#4f46e5" stroke-width="2"/>'
            f"{dots}</svg>"
        )

    bars = "".join(
        f'<div style="display:flex;align-items:center;gap:8px;margin:4px 0">'
        f'<span style="width:80px;text-align:right">{label}</span>'
        f'<div style="background:{colors[i % len(colors)]};height:20px;'
        f'width:{abs(val) / max_val * 300:.0f}px;border-radius:3px;transition:width 0.3s" '
        f'title="{label}: {val:.4f}">{val:.2f}</div></div>'
        for i, (label, val) in enumerate(items)
    )
    return f'<div style="font-family:system-ui;padding:16px"><h3>{title}</h3>{bars}</div>'


def _render_mermaid(items: list[tuple[str, float]], title: str, chart_type: str) -> str:
    if chart_type == "pie":
        sections = "\n".join(f'  "{lbl}" : {abs(v):.2f}' for lbl, v in items)
        return f"```mermaid\npie title {title}\n{sections}\n```"

    if chart_type == "line":
        points = "  ".join(f'["{lbl}", {v:.2f}]' for lbl, v in items)
        return f'```mermaid\nxychart-beta\n  title "{title}"\n  line [{points}]\n```'

    labels = " | ".join(lbl for lbl, _ in items)
    values = " | ".join(f"{v:.2f}" for _, v in items)
    return (
        f'```mermaid\nxychart-beta\n  title "{title}"\n  x-axis [{labels}]\n'
        f'  y-axis "Value" 0 --> {max(v for _, v in items):.2f}\n  bar [{values}]\n```'
    )


def _render_svg(items: list[tuple[str, float]], title: str, chart_type: str) -> str:
    if chart_type == "pie":
        total = sum(abs(v) for _, v in items) or 1.0
        cx, cy, r = 150, 150, 100
        start_angle = -90
        paths = []
        for i, (label, val) in enumerate(items):
            angle = abs(val) / total * 360
            end_angle = start_angle + angle
            x1 = cx + r * math.cos(math.radians(start_angle))
            y1 = cy + r * math.sin(math.radians(start_angle))
            x2 = cx + r * math.cos(math.radians(end_angle))
            y2 = cy + r * math.sin(math.radians(end_angle))
            large_arc = 1 if angle > 180 else 0
            colors = ["#4f46e5", "#059669", "#d97706", "#dc2626", "#7c3aed"]
            color = colors[i % len(colors)]
            paths.append(
                f'<path d="M{cx},{cy} L{x1:.1f},{y1:.1f} A{r},{r} 0 {large_arc},1 {x2:.1f},{y2:.1f} Z" '
                f'fill="{color}" stroke="white" stroke-width="2"><title>{label}: {val:.2f}</title></path>'
            )
            start_angle = end_angle
        return (
            f'<svg viewBox="0 0 300 300">{"".join(paths)}'
            f'<text x="150" y="290" text-anchor="middle" font-size="12">{title}</text></svg>'
        )

    return _render_html(items, title, chart_type)


async def execute(args: dict, context: dict) -> str:
    data = args.get("data", args.get("values", {}))
    if not data:
        return "Error: 'data' required (dict/list/CSV/JSON of label:value pairs)"

    fmt = args.get("format", args.get("fmt", "ascii"))
    chart_type = args.get("type", args.get("chart", "auto"))
    title = args.get("title", "Visualization")
    sort = args.get("sort", "none")
    top_n = int(args.get("top_n", args.get("top", 0)))
    normalize = bool(args.get("normalize", False))

    try:
        items = _parse_data(data)
        if not items:
            return "Error: could not parse data into label:value pairs"

        items = _preprocess(items, sort=sort, top_n=top_n, normalize=normalize)

        if chart_type == "auto":
            chart_type = _recommend_chart(items)

        if fmt == "ascii":
            if chart_type == "bar":
                return _render_ascii_bar(items, title)
            elif chart_type == "line":
                return _render_ascii_line(items, title)
            elif chart_type == "pie":
                return _render_ascii_pie(items, title)
            return _render_ascii_bar(items, title)
        elif fmt == "html":
            return _render_html(items, title, chart_type)
        elif fmt == "svg":
            return _render_svg(items, title, chart_type)
        elif fmt == "mermaid":
            return _render_mermaid(items, title, chart_type)
        else:
            return f"Unknown format '{fmt}'. Supported: ascii, html, svg, mermaid"

    except Exception as e:
        return f"Visualization error: {e}"
