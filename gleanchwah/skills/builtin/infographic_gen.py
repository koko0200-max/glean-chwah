"""infographic_gen - Infographic and data card generation skill.

Ported and adapted from SenseNova-Skills (infographic generation)
and baoyu-skills (image/card generation).

Generates data-driven infographic cards: metric cards, comparison tables,
timeline visualizations, and structured visual summaries as HTML/SVG.
"""

from __future__ import annotations

import html
from datetime import datetime

skill_meta = {
    "name": "infographic_gen",
    "description": "Generate infographic cards: metric cards, comparisons, timelines, visual summaries as HTML/SVG",
    "category": "visualization",
    "version": "1.0.0",
    "source": "adapted from SenseNova-Skills infographic + baoyu-skills card generation",
    "license": "MIT",
}


async def execute(args: dict, context: dict) -> str:
    """Generate an infographic from data.

    Args:
      - template (str): "metric_card" | "comparison" | "timeline" | "summary" | "kpi_dashboard" (required)
      - title (str): Infographic title
      - subtitle (str): Subtitle/description
      - data (list[dict]): Data points for the infographic
      - metrics (dict[str, str|number]): Key metrics for metric_card / kpi_dashboard
      - timeline_events (list[dict]): Events with date/title/description for timeline
      - output_format (str): "html" | "svg" | "markdown" (default "html")
      - theme (str): "light" | "dark" | "blue" | "warm" (default "light")

    Returns:
        Generated infographic as HTML/SVG/Markdown string.
    """
    template = args.get("template", "").strip()
    if not template:
        return "❌ No template specified. Use: metric_card | comparison | timeline | summary | kpi_dashboard"

    title = args.get("title", "Infographic")
    subtitle = args.get("subtitle", "")
    output_format = args.get("output_format", "html")
    theme = args.get("theme", "light")

    logger = context.get("logger")
    if logger:
        logger.info("infographic_gen: template=%s theme=%s", template, theme)

    if output_format == "html":
        if template == "metric_card":
            return _gen_metric_card_html(title, subtitle, args.get("metrics", {}), theme)
        elif template == "comparison":
            return _gen_comparison_html(title, subtitle, args.get("data", []), theme)
        elif template == "timeline":
            return _gen_timeline_html(title, subtitle, args.get("timeline_events", []), theme)
        elif template == "summary":
            return _gen_summary_html(title, subtitle, args.get("data", []), theme)
        elif template == "kpi_dashboard":
            return _gen_kpi_dashboard_html(
                title, subtitle, args.get("metrics", {}), args.get("data", []), theme
            )
        else:
            return f"❌ Unknown template: {template}"
    elif output_format == "markdown":
        return _gen_markdown(title, subtitle, template, args)
    else:
        return f"❌ Unsupported output_format: {output_format}"


_THEMES = {
    "light": {
        "bg": "#f8f9fa",
        "card": "#ffffff",
        "text": "#1f2933",
        "accent": "#2f6fed",
        "accent2": "#0f9d8b",
        "border": "#e4e7eb",
    },
    "dark": {
        "bg": "#1a1a2e",
        "card": "#16213e",
        "text": "#e0e0e0",
        "accent": "#64ffda",
        "accent2": "#ff6b6b",
        "border": "#0f3460",
    },
    "blue": {
        "bg": "#e3f2fd",
        "card": "#ffffff",
        "text": "#0d47a1",
        "accent": "#1976d2",
        "accent2": "#00acc1",
        "border": "#bbdefb",
    },
    "warm": {
        "bg": "#fff8e1",
        "card": "#ffffff",
        "text": "#5d4037",
        "accent": "#ff6f00",
        "accent2": "#f4511e",
        "border": "#ffe0b2",
    },
}


def _gen_metric_card_html(title: str, subtitle: str, metrics: dict, theme: str) -> str:
    """Generate a metric card infographic."""
    t = _THEMES.get(theme, _THEMES["light"])
    cards = ""
    for label, value in metrics.items():
        cards += f"""
        <div style="flex:1;min-width:180px;background:{t["card"]};border-radius:12px;padding:24px;text-align:center;border:1px solid {t["border"]};box-shadow:0 2px 8px rgba(0,0,0,0.08);">
          <div style="font-size:32px;font-weight:700;color:{t["accent"]};margin-bottom:8px;">{html.escape(str(value))}</div>
          <div style="font-size:14px;color:{t["text"]};opacity:0.7;">{html.escape(label)}</div>
        </div>"""
    return f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>{html.escape(title)}</title></head>
<body style="margin:0;padding:32px;background:{t["bg"]};font-family:-apple-system,'Segoe UI','PingFang SC',sans-serif;">
  <div style="max-width:800px;margin:0 auto;">
    <h1 style="color:{t["text"]};font-size:24px;margin-bottom:4px;">{html.escape(title)}</h1>
    <p style="color:{t["text"]};opacity:0.6;font-size:14px;margin-bottom:24px;">{html.escape(subtitle)}</p>
    <div style="display:flex;gap:16px;flex-wrap:wrap;">{cards}
    </div>
  </div>
</body></html>"""


def _gen_comparison_html(title: str, subtitle: str, data: list[dict], theme: str) -> str:
    """Generate a comparison table infographic."""
    t = _THEMES.get(theme, _THEMES["light"])
    rows = ""
    for item in data:
        rows += f"""
      <tr>
        <td style="padding:12px;border-bottom:1px solid {t["border"]};font-weight:600;color:{t["accent"]};">{html.escape(str(item.get("name", "")))}</td>
        <td style="padding:12px;border-bottom:1px solid {t["border"]};color:{t["text"]};">{html.escape(str(item.get("value", "")))}</td>
        <td style="padding:12px;border-bottom:1px solid {t["border"]};color:{t["accent2"]};">{html.escape(str(item.get("score", item.get("change", ""))))}</td>
      </tr>"""
    return f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>{html.escape(title)}</title></head>
<body style="margin:0;padding:32px;background:{t["bg"]};font-family:-apple-system,'Segoe UI','PingFang SC',sans-serif;">
  <div style="max-width:800px;margin:0 auto;">
    <h1 style="color:{t["text"]};font-size:24px;margin-bottom:4px;">{html.escape(title)}</h1>
    <p style="color:{t["text"]};opacity:0.6;font-size:14px;margin-bottom:24px;">{html.escape(subtitle)}</p>
    <table style="width:100%;border-collapse:collapse;background:{t["card"]};border-radius:12px;overflow:hidden;box-shadow:0 2px 8px rgba(0,0,0,0.08);">
      <thead><tr style="background:{t["accent"]};color:white;">
        <th style="padding:12px;text-align:left;">项目</th>
        <th style="padding:12px;text-align:left;">数值</th>
        <th style="padding:12px;text-align:left;">评分/变化</th>
      </tr></thead>
      <tbody>{rows}
      </tbody>
    </table>
  </div>
</body></html>"""


def _gen_timeline_html(title: str, subtitle: str, events: list[dict], theme: str) -> str:
    """Generate a timeline infographic."""
    t = _THEMES.get(theme, _THEMES["light"])
    items = ""
    for i, event in enumerate(events):
        side = "left" if i % 2 == 0 else "right"
        items += f"""
        <div style="display:flex;{"flex-direction:row-reverse" if side == "right" else ""};margin-bottom:24px;">
          <div style="flex:1;padding:0 20px;">
            <div style="background:{t["card"]};border-radius:12px;padding:16px;border:1px solid {t["border"]};box-shadow:0 2px 8px rgba(0,0,0,0.08);">
              <div style="color:{t["accent"]};font-weight:700;font-size:14px;margin-bottom:4px;">{html.escape(str(event.get("date", "")))}</div>
              <div style="color:{t["text"]};font-weight:600;margin-bottom:4px;">{html.escape(str(event.get("title", "")))}</div>
              <div style="color:{t["text"]};opacity:0.7;font-size:13px;">{html.escape(str(event.get("description", "")))}</div>
            </div>
          </div>
          <div style="width:2px;background:{t["accent"]};position:relative;">
            <div style="width:12px;height:12px;background:{t["accent2"]};border-radius:50%;position:absolute;left:-5px;top:16px;"></div>
          </div>
          <div style="flex:1;"></div>
        </div>"""
    return f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>{html.escape(title)}</title></head>
<body style="margin:0;padding:32px;background:{t["bg"]};font-family:-apple-system,'Segoe UI','PingFang SC',sans-serif;">
  <div style="max-width:700px;margin:0 auto;">
    <h1 style="color:{t["text"]};font-size:24px;margin-bottom:4px;">{html.escape(title)}</h1>
    <p style="color:{t["text"]};opacity:0.6;font-size:14px;margin-bottom:24px;">{html.escape(subtitle)}</p>
    {items}
  </div>
</body></html>"""


def _gen_summary_html(title: str, subtitle: str, data: list[dict], theme: str) -> str:
    """Generate a summary card with key takeaways."""
    t = _THEMES.get(theme, _THEMES["light"])
    items = ""
    for i, item in enumerate(data, 1):
        icon = item.get("icon", "📊")
        items += f"""
        <div style="display:flex;gap:12px;margin-bottom:16px;align-items:flex-start;">
          <div style="font-size:24px;flex-shrink:0;">{icon}</div>
          <div>
            <div style="font-weight:600;color:{t["text"]};margin-bottom:2px;">{html.escape(str(item.get("title", f"要点 {i}")))}</div>
            <div style="color:{t["text"]};opacity:0.7;font-size:13px;">{html.escape(str(item.get("description", "")))}</div>
          </div>
        </div>"""
    return f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>{html.escape(title)}</title></head>
<body style="margin:0;padding:32px;background:{t["bg"]};font-family:-apple-system,'Segoe UI','PingFang SC',sans-serif;">
  <div style="max-width:600px;margin:0 auto;background:{t["card"]};border-radius:16px;padding:32px;border:1px solid {t["border"]};box-shadow:0 4px 16px rgba(0,0,0,0.08);">
    <h1 style="color:{t["accent"]};font-size:22px;margin:0 0 4px;">{html.escape(title)}</h1>
    <p style="color:{t["text"]};opacity:0.6;font-size:14px;margin:0 0 24px;">{html.escape(subtitle)}</p>
    {items}
    <div style="margin-top:24px;padding-top:16px;border-top:1px solid {t["border"]};font-size:12px;color:{t["text"]};opacity:0.5;">
      Generated by GleanChwah · {datetime.now().strftime("%Y-%m-%d")}
    </div>
  </div>
</body></html>"""


def _gen_kpi_dashboard_html(
    title: str, subtitle: str, metrics: dict, data: list[dict], theme: str
) -> str:
    """Generate a KPI dashboard with metric cards + data table."""
    metric_cards = _gen_metric_card_html("", "", metrics, theme)
    # Extract just the cards div
    cards_div = (
        metric_cards.split('<div style="display:flex;gap:16px;flex-wrap:wrap;">')[1].split(
            "</div>\n    </div>"
        )[0]
        if '<div style="display:flex' in metric_cards
        else ""
    )

    t = _THEMES.get(theme, _THEMES["light"])
    table_rows = ""
    for item in data:
        table_rows += f"<tr><td style='padding:8px;border-bottom:1px solid {t['border']};'>{html.escape(str(item.get('label', '')))}</td><td style='padding:8px;border-bottom:1px solid {t['border']};color:{t['accent']};font-weight:600;'>{html.escape(str(item.get('value', '')))}</td></tr>"

    return f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>{html.escape(title)}</title></head>
<body style="margin:0;padding:32px;background:{t["bg"]};font-family:-apple-system,'Segoe UI','PingFang SC',sans-serif;">
  <div style="max-width:900px;margin:0 auto;">
    <h1 style="color:{t["text"]};font-size:24px;margin-bottom:4px;">{html.escape(title)}</h1>
    <p style="color:{t["text"]};opacity:0.6;font-size:14px;margin-bottom:24px;">{html.escape(subtitle)}</p>
    <div style="display:flex;gap:16px;flex-wrap:wrap;margin-bottom:24px;">{cards_div}
    </div>
    <div style="background:{t["card"]};border-radius:12px;padding:20px;border:1px solid {t["border"]};">
      <table style="width:100%;border-collapse:collapse;">
        <thead><tr style="border-bottom:2px solid {t["accent"]};"><th style="padding:8px;text-align:left;color:{t["text"]};">指标</th><th style="padding:8px;text-align:left;color:{t["text"]};">数值</th></tr></thead>
        <tbody>{table_rows}</tbody>
      </table>
    </div>
  </div>
</body></html>"""


def _gen_markdown(title: str, subtitle: str, template: str, args: dict) -> str:
    """Generate a markdown representation of the infographic."""
    lines = [f"# {title}", ""]
    if subtitle:
        lines.append(f"*{subtitle}*")
        lines.append("")

    if template == "metric_card":
        metrics = args.get("metrics", {})
        lines.append("| 指标 | 数值 |")
        lines.append("|------|------|")
        for label, value in metrics.items():
            lines.append(f"| {label} | {value} |")

    elif template == "comparison":
        data = args.get("data", [])
        lines.append("| 项目 | 数值 | 评分 |")
        lines.append("|------|------|------|")
        for item in data:
            lines.append(
                f"| {item.get('name', '')} | {item.get('value', '')} | {item.get('score', '')} |"
            )

    elif template == "timeline":
        events = args.get("timeline_events", [])
        for event in events:
            lines.append(
                f"- **{event.get('date', '')}** — {event.get('title', '')}: {event.get('description', '')}"
            )

    elif template == "summary":
        data = args.get("data", [])
        for i, item in enumerate(data, 1):
            lines.append(
                f"{i}. **{item.get('title', f'要点 {i}')}** — {item.get('description', '')}"
            )

    lines.append("")
    return "\n".join(lines)
