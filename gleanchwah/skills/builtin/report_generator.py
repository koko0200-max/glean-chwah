"""report_generator - End-to-end report generation skill.

Ported and adapted from SenseNova-Skills (PPT generation + deep research)
and tfriedel/claude-office-skills (lightweight office report).

Generates structured reports from data: executive summary, analysis
sections, charts/tables descriptions, and export-ready formatting.
Tailored for 产销报告 and 备库专题报告 scenarios.
"""

from __future__ import annotations

import json
from datetime import datetime

skill_meta = {
    "name": "report_generator",
    "description": "End-to-end report generation: executive summary, analysis sections, charts, export formatting",
    "category": "business",
    "version": "1.0.0",
    "source": "adapted from SenseNova-Skills + tfriedel/claude-office-skills",
    "license": "MIT",
}


async def execute(args: dict, context: dict) -> str:
    """Generate a structured report.

    Args:
      - action (str): "generate" | "template" | "sections" | "executive" (required)
      - title (str): Report title
      - report_type (str): "production_sales" | "inventory" | "performance" | "custom"
      - data (dict): Report data with metrics, tables, and insights
      - template_name (str): Predefined template name
      - period (str): Reporting period (e.g. "2026年7月")
      - author (str): Report author
      - output_format (str): "markdown" | "html" | "json" (default "markdown")

    Returns:
        Generated report.
    """
    action = args.get("action", "").strip()
    if not action:
        return "❌ No action specified. Use: generate | template | sections | executive"

    logger = context.get("logger")
    if logger:
        logger.info("report_generator: action=%s", action)

    if action == "generate":
        return _generate_report(args)
    elif action == "template":
        return _get_template(args)
    elif action == "sections":
        return _list_sections(args)
    elif action == "executive":
        return _generate_executive_summary(args)
    else:
        return f"❌ Unknown action: {action}"


def _generate_report(args: dict) -> str:
    """Generate a full structured report."""
    title = args.get("title", "分析报告")
    report_type = args.get("report_type", "custom")
    period = args.get("period", datetime.now().strftime("%Y年%m月"))
    author = args.get("author", "GleanChwah")
    data = args.get("data", {})
    output_format = args.get("output_format", "markdown")

    now = datetime.now().strftime("%Y-%m-%d")

    # Build report based on type
    if report_type == "production_sales":
        sections = _build_production_sales_report(title, period, data)
    elif report_type == "inventory":
        sections = _build_inventory_report(title, period, data)
    elif report_type == "performance":
        sections = _build_performance_report(title, period, data)
    else:
        sections = _build_custom_report(title, period, data)

    lines = [
        f"# {title}",
        "",
        f"**报告期:** {period}  ",
        f"**编制人:** {author}  ",
        f"**生成日期:** {now}  ",
        "",
        "---",
        "",
    ]

    for section in sections:
        lines.append(section)
        lines.append("")

    lines.append("---")
    lines.append(f"*本报告由 GleanChwah report_generator 技能自动生成 · {now}*")

    report = "\n".join(lines)

    if output_format == "html":
        return _to_html(report)
    elif output_format == "json":
        return json.dumps(
            {
                "title": title,
                "period": period,
                "author": author,
                "date": now,
                "sections": sections,
            },
            ensure_ascii=False,
            indent=2,
        )
    return report


def _build_production_sales_report(title: str, period: str, data: dict) -> list[str]:
    """Build 产销分析报告 sections."""
    metrics = data.get("metrics", {})
    regions = data.get("regions", [])
    products = data.get("products", [])
    insights = data.get("insights", [])

    sections: list[str] = []

    # Executive summary
    sections.append("## 一、核心摘要\n")
    if metrics:
        for label, value in metrics.items():
            sections.append(f"- **{label}:** {value}")
    else:
        sections.append("- 本期产销数据概况（请补充具体指标）")
    sections.append("")

    # Production analysis
    sections.append("## 二、生产完成情况\n")
    sections.append("| 产品线 | 计划产量 | 实际产量 | 完成率 | 备注 |")
    sections.append("|--------|---------|---------|--------|------|")
    if products:
        for p in products:
            sections.append(
                f"| {p.get('name', '—')} | {p.get('planned', '—')} | {p.get('actual', '—')} | {p.get('rate', '—')} | {p.get('note', '—')} |"
            )
    else:
        sections.append("| (请补充产品线数据) | | | | |")
    sections.append("")

    # Regional sales
    sections.append("## 三、分区域销售情况\n")
    sections.append("| 区域 | 销售额 | 目标 | 达成率 | 环比变化 |")
    sections.append("|------|--------|------|--------|---------|")
    if regions:
        for r in regions:
            sections.append(
                f"| {r.get('name', '—')} | {r.get('sales', '—')} | {r.get('target', '—')} | {r.get('rate', '—')} | {r.get('mom', '—')} |"
            )
    else:
        sections.append("| (请补充区域数据) | | | | |")
    sections.append("")

    # Insights and recommendations
    sections.append("## 四、分析洞察与建议\n")
    if insights:
        for i, ins in enumerate(insights, 1):
            sections.append(f"{i}. {ins}")
    else:
        sections.append("1. **产销协调:** 建议关注库存周转率较低的产品线")
        sections.append("2. **区域差异:** 建议对达成率较低的区域进行专项分析")
        sections.append("3. **备库建议:** 根据销售趋势调整下期备库计划")
    sections.append("")

    sections.append("## 五、下期工作重点\n")
    sections.append("- [ ] 跟进未达成目标的区域/产品线")
    sections.append("- [ ] 优化库存结构，降低滞销品占比")
    sections.append("- [ ] 召开产销协调会议，对齐下期计划")

    return sections


def _build_inventory_report(title: str, period: str, data: dict) -> list[str]:
    """Build 备库/库存专题报告 sections."""
    items = data.get("items", [])
    alerts = data.get("alerts", [])

    sections: list[str] = []

    sections.append("## 一、库存概览\n")
    sections.append(f"- **库存品类数:** {len(items)}")
    sections.append(f"- **预警品类数:** {len(alerts)}")
    sections.append("")

    sections.append("## 二、库存明细\n")
    sections.append("| 品类 | 当前库存 | 安全库存 | 周转天数 | 状态 |")
    sections.append("|------|---------|---------|---------|------|")
    if items:
        for item in items:
            status = item.get("status", "正常")
            icon = "🔴" if "缺货" in status else "🟡" if "偏低" in status else "🟢"
            sections.append(
                f"| {item.get('name', '—')} | {item.get('stock', '—')} | {item.get('safety', '—')} | {item.get('days', '—')} | {icon} {status} |"
            )
    else:
        sections.append("| (请补充库存数据) | | | | |")
    sections.append("")

    sections.append("## 三、缺货预警\n")
    if alerts:
        for a in alerts:
            sections.append(f"- 🔴 **{a.get('name', '—')}**: {a.get('message', '库存不足')}")
    else:
        sections.append("- ✅ 当前无缺货预警")
    sections.append("")

    sections.append("## 四、备库建议\n")
    sections.append("1. 对缺货品类优先安排补货")
    sections.append("2. 对周转天数过长的品类考虑促销消化")
    sections.append("3. 结合销售旺季预测调整安全库存水位")

    return sections


def _build_performance_report(title: str, period: str, data: dict) -> list[str]:
    """Build 绩效/经营分析报告 sections."""
    kpis = data.get("kpis", {})
    departments = data.get("departments", [])

    sections: list[str] = []

    sections.append("## 一、关键绩效指标\n")
    sections.append("| 指标 | 本期值 | 目标值 | 达成率 | 评级 |")
    sections.append("|------|--------|--------|--------|------|")
    if kpis:
        for label, vals in kpis.items():
            if isinstance(vals, dict):
                actual = vals.get("actual", "—")
                target = vals.get("target", "—")
                rate = vals.get("rate", "—")
                grade = vals.get("grade", "—")
                sections.append(f"| {label} | {actual} | {target} | {rate} | {grade} |")
    else:
        sections.append("| (请补充KPI数据) | | | | |")
    sections.append("")

    sections.append("## 二、分部门绩效\n")
    sections.append("| 部门 | 核心指标 | 达成率 | 亮点 | 待改进 |")
    sections.append("|------|---------|--------|------|--------|")
    if departments:
        for d in departments:
            sections.append(
                f"| {d.get('name', '—')} | {d.get('metric', '—')} | {d.get('rate', '—')} | {d.get('highlight', '—')} | {d.get('improvement', '—')} |"
            )
    else:
        sections.append("| (请补充部门数据) | | | | |")
    sections.append("")

    sections.append("## 三、综合评价\n")
    sections.append("1. **优势:** 本期整体表现...")
    sections.append("2. **不足:** 需要关注的领域...")
    sections.append("3. **建议:** 下期改进方向...")

    return sections


def _build_custom_report(title: str, period: str, data: dict) -> list[str]:
    """Build a custom report from provided data."""
    sections_data = data.get("sections", [])
    sections: list[str] = []

    if sections_data:
        for sec in sections_data:
            heading = sec.get("heading", "")
            content = sec.get("content", "")
            sections.append(f"## {heading}\n\n{content}")
    else:
        sections.append("## 数据概览\n")
        sections.append("（请提供报告数据）")
        sections.append("")

        sections.append("## 详细分析\n")
        sections.append("（请提供分析内容）")

    return sections


def _generate_executive_summary(args: dict) -> str:
    """Generate just the executive summary section."""
    data = args.get("data", {})
    period = args.get("period", datetime.now().strftime("%Y年%m月"))
    metrics = data.get("metrics", {})
    insights = data.get("insights", [])

    lines = [
        f"# 执行摘要 — {period}",
        "",
    ]

    if metrics:
        lines.append("## 核心指标")
        lines.append("")
        for label, value in metrics.items():
            lines.append(f"- **{label}:** {value}")
        lines.append("")

    if insights:
        lines.append("## 关键发现")
        lines.append("")
        for i, ins in enumerate(insights, 1):
            lines.append(f"{i}. {ins}")
        lines.append("")

    lines.append("## 结论与建议")
    lines.append("- 建议关注核心指标的趋势变化")
    lines.append("- 对异常数据项进行深入分析")
    lines.append("- 制定针对性的改进措施")

    return "\n".join(lines)


def _get_template(args: dict) -> str:
    """Return a report template."""
    report_type = args.get("report_type", "production_sales")

    templates = {
        "production_sales": {
            "title": "产销分析报告",
            "report_type": "production_sales",
            "period": "2026年7月",
            "data": {
                "metrics": {
                    "总产量": "请填写",
                    "总销量": "请填写",
                    "产销比": "请填写",
                    "库存周转天数": "请填写",
                },
                "products": [
                    {
                        "name": "产品A",
                        "planned": 1000,
                        "actual": 950,
                        "rate": "95%",
                        "note": "正常",
                    },
                ],
                "regions": [
                    {"name": "华东", "sales": 500, "target": 600, "rate": "83%", "mom": "+5%"},
                ],
                "insights": [
                    "产品A产销比偏高，建议适度减产",
                    "华东区达成率偏低，需重点跟进",
                ],
            },
        },
        "inventory": {
            "title": "备库专题报告",
            "report_type": "inventory",
            "period": "2026年7月",
            "data": {
                "items": [
                    {"name": "品类A", "stock": 500, "safety": 200, "days": 15, "status": "正常"},
                    {"name": "品类B", "stock": 80, "safety": 150, "days": 3, "status": "偏低"},
                ],
                "alerts": [
                    {"name": "品类B", "message": "库存低于安全线，建议立即补货"},
                ],
            },
        },
    }

    template = templates.get(report_type, templates["production_sales"])
    return f"```json\n{json.dumps(template, ensure_ascii=False, indent=2)}\n```"


def _list_sections(args: dict) -> str:
    """List available report section types."""
    return """# 报告章节类型

| 报告类型 | 章节结构 |
|---------|---------|
| production_sales | 核心摘要 → 生产完成 → 分区域销售 → 洞察建议 → 下期重点 |
| inventory | 库存概览 → 库存明细 → 缺货预警 → 备库建议 |
| performance | KPI指标 → 分部门绩效 → 综合评价 |
| custom | 自定义章节 |

## 使用方法
1. 用 `action=template` 获取报告模板
2. 填充模板中的数据字段
3. 用 `action=generate` 生成完整报告
4. 用 `action=executive` 单独生成执行摘要
"""


def _to_html(markdown_text: str) -> str:
    """Simple markdown to HTML conversion."""
    lines = markdown_text.splitlines()
    html_lines = [
        "<!DOCTYPE html>",
        "<html><head><meta charset='UTF-8'>",
        "<style>body{font-family:sans-serif;max-width:900px;margin:40px auto;padding:20px;line-height:1.8;}",
        "table{border-collapse:collapse;width:100%;}th,td{border:1px solid #ddd;padding:8px;}",
        "th{background:#f0f3f8;}</style></head><body>",
    ]

    in_table = False
    for line in lines:
        if line.startswith("# "):
            html_lines.append(f"<h1>{line[2:]}</h1>")
        elif line.startswith("## "):
            html_lines.append(f"<h2>{line[3:]}</h2>")
        elif line.startswith("| "):
            if not in_table:
                html_lines.append("<table>")
                in_table = True
            cells = [c.strip() for c in line.split("|")[1:-1]]
            if all("---" in c or c == "" for c in cells):
                continue  # Skip separator row
            tag = "th" if "th" in line.lower() else "td"
            row = "".join(f"<{tag}>{c}</{tag}>" for c in cells)
            html_lines.append(f"<tr>{row}</tr>")
        elif in_table:
            html_lines.append("</table>")
            in_table = False
            if line.strip():
                html_lines.append(f"<p>{line}</p>")
        elif line.startswith("- "):
            html_lines.append(f"<li>{line[2:]}</li>")
        elif line.strip() == "---":
            html_lines.append("<hr>")
        elif line.strip():
            html_lines.append(f"<p>{line}</p>")

    if in_table:
        html_lines.append("</table>")

    html_lines.append("</body></html>")
    return "\n".join(html_lines)
