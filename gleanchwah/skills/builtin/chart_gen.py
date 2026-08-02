"""chart_gen - Generate charts (ASCII/HTML)"""

skill_meta = {
    "name": "chart_gen",
    "description": "Generate bar/line/pie charts as ASCII or HTML",
    "category": "data",
    "version": "1.0.0",
}


async def execute(args: dict, context: dict) -> str:
    chart_type = args.get("type", "bar")
    data = args.get("data", {})
    title = args.get("title", "Chart")
    if not data:
        return "Error: 'data' required (dict of label:value)"
    try:
        items = list(data.items())
        max_val = max(v for v in items if isinstance(v[1], (int, float)))
        if chart_type == "bar":
            lines = [f"📊 {title}"]
            for label, val in items:
                bar = "█" * int((val / max_val) * 30) if max_val > 0 else "▏"
                lines.append(f"  {label:<12} {bar} {val}")
            return "\n".join(lines)
        elif chart_type == "html_bar":
            bars = "".join(
                f"<div style='margin:4px 0'><span>{k}</span><div style='background:#4f46e5;height:24px;width:{int(v / max_val * 300)}px;border-radius:4px;color:white;padding:2px 8px'>{v}</div></div>"
                for k, v in items
            )
            return f"<div><h3>{title}</h3>{bars}</div>"
        else:
            return f"Chart type '{chart_type}' not supported. Try 'bar' or 'html_bar'"
    except Exception as e:
        return f"Chart error: {e}"
