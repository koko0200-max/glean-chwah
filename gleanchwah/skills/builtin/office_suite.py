"""office_suite - Office五件套 (Word/Excel/PowerPoint/PDF/Email).

参考竞品 OpenHands/Devin 的文档处理能力，补齐Office五件套:
  1. Word: 文档创建/读取/编辑 (纯Python实现, 无需python-docx)
  2. Excel: 表格创建/读取/分析 (CSV/TSV/JSON互转)
  3. PowerPoint: 幻灯片生成 (Markdown→Slide)
  4. PDF: 文本提取/合并/拆分 (复用现有pdf_processing)
  5. Email: 撰写/模板 (复用现有email skill)
"""

skill_meta = {
    "name": "office_suite",
    "description": "Office suite: Word, Excel, PowerPoint, PDF, Email operations",
    "category": "document",
    "version": "1.0.0",
}

import csv  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
from datetime import datetime  # noqa: E402


def _word_create(title: str, sections: list[dict], fmt: str = "markdown") -> str:
    """创建Word文档(以Markdown/HTML/纯文本格式输出)."""
    if fmt == "html":
        lines = [
            "<!DOCTYPE html>",
            '<html><head><meta charset="utf-8">',
            f"<title>{title}</title></head><body>",
            f"<h1>{title}</h1>",
        ]
        for sec in sections:
            heading = sec.get("heading", "")
            content = sec.get("content", "")
            level = sec.get("level", 2)
            lines.append(f"<h{level}>{heading}</h{level}>")
            lines.append(f"<p>{content}</p>")
        lines.append("</body></html>")
        return "\n".join(lines)

    lines = [f"# {title}", ""]
    for sec in sections:
        heading = sec.get("heading", "")
        content = sec.get("content", "")
        level = sec.get("level", 2)
        prefix = "#" * level
        lines.append(f"{prefix} {heading}")
        lines.append("")
        lines.append(content)
        lines.append("")
    return "\n".join(lines)


def _word_read(content: str) -> dict:
    """读取Word文档内容(Markdown格式解析)."""
    sections = []
    current_heading = ""
    current_content = []
    for line in content.split("\n"):
        if line.startswith("#"):
            if current_heading or current_content:
                sections.append(
                    {
                        "heading": current_heading,
                        "content": "\n".join(current_content).strip(),
                    }
                )
            current_heading = line.lstrip("#").strip()
            current_content = []
        else:
            current_content.append(line)
    if current_heading or current_content:
        sections.append(
            {
                "heading": current_heading,
                "content": "\n".join(current_content).strip(),
            }
        )
    return {"sections": sections, "section_count": len(sections)}


def _excel_create(data: list[list], headers: list[str] | None = None, fmt: str = "csv") -> str:
    """创建Excel表格(CSV/TSV/JSON格式)."""
    if fmt == "json":
        rows = [dict(zip(headers, row, strict=False)) for row in data] if headers else data
        return json.dumps(rows, indent=2, default=str)

    delimiter = "\t" if fmt == "tsv" else ","
    output = io.StringIO()
    writer = csv.writer(output, delimiter=delimiter)
    if headers:
        writer.writerow(headers)
    for row in data:
        writer.writerow(row)
    return output.getvalue()


def _excel_read(content: str, fmt: str = "csv") -> dict:
    """读取Excel表格内容."""
    if fmt == "json":
        data = json.loads(content)
        return {"rows": data, "row_count": len(data)}

    delimiter = "\t" if fmt == "tsv" else ","
    reader = csv.reader(io.StringIO(content), delimiter=delimiter)
    rows = list(reader)
    headers = rows[0] if rows else []
    data_rows = rows[1:] if len(rows) > 1 else []
    return {
        "headers": headers,
        "rows": data_rows,
        "row_count": len(data_rows),
        "column_count": len(headers),
    }


def _excel_analyze(data: list[list], headers: list[str] | None = None) -> dict:
    """分析Excel表格数据."""
    if not data:
        return {"error": "No data to analyze"}

    numeric_cols: dict[str, list[float]] = {}
    for row in data:
        for j, val in enumerate(row):
            col_name = headers[j] if headers and j < len(headers) else f"col_{j}"
            try:
                num = float(val)
                if col_name not in numeric_cols:
                    numeric_cols[col_name] = []
                numeric_cols[col_name].append(num)
            except (ValueError, TypeError):
                continue

    stats = {}
    for col, values in numeric_cols.items():
        if values:
            stats[col] = {
                "count": len(values),
                "sum": sum(values),
                "mean": sum(values) / len(values),
                "min": min(values),
                "max": max(values),
            }

    return {
        "total_rows": len(data),
        "numeric_columns": list(numeric_cols.keys()),
        "statistics": stats,
    }


def _ppt_create(title: str, slides: list[dict]) -> str:
    """创建PowerPoint演示文稿(Markdown/HTML格式)."""
    lines = [
        f"# {title}",
        "",
        f"Created: {datetime.now().isoformat()}",
        f"Slides: {len(slides)}",
        "",
        "---",
        "",
    ]

    for i, slide in enumerate(slides, 1):
        slide_title = slide.get("title", f"Slide {i}")
        slide_content = slide.get("content", "")
        slide_type = slide.get("type", "content")

        lines.append(f"## Slide {i}: {slide_title}")
        lines.append("")

        if slide_type == "bullets":
            for bullet in slide.get("bullets", []):
                lines.append(f"  - {bullet}")
        elif slide_type == "table":
            table_data = slide.get("table", [])
            if table_data:
                for row in table_data:
                    lines.append("| " + " | ".join(str(c) for c in row) + " |")
        else:
            lines.append(slide_content)

        lines.append("")
        lines.append("---")
        lines.append("")

    return "\n".join(lines)


def _ppt_from_markdown(content: str) -> dict:
    """从Markdown解析幻灯片."""
    slides = []
    current_title = ""
    current_content = []
    for line in content.split("\n"):
        if line.startswith("## ") and "Slide" in line:
            if current_title or current_content:
                slides.append(
                    {
                        "title": current_title,
                        "content": "\n".join(current_content).strip(),
                    }
                )
            current_title = line.replace("## ", "").strip()
            current_content = []
        elif line.strip() != "---":
            current_content.append(line)
    if current_title or current_content:
        slides.append(
            {
                "title": current_title,
                "content": "\n".join(current_content).strip(),
            }
        )
    return {"slides": slides, "slide_count": len(slides)}


async def execute(args: dict, context: dict) -> str:
    app = args.get("app", args.get("type", ""))
    action = args.get("action", "")

    try:
        if app == "word":
            if action == "create":
                title = args.get("title", "Untitled")
                sections = args.get("sections", [])
                fmt = args.get("format", "markdown")
                return _word_create(title, sections, fmt)
            elif action == "read":
                content = args.get("content", "")
                return json.dumps(_word_read(content), indent=2, ensure_ascii=False)
            return "Word actions: create, read"

        if app == "excel":
            if action == "create":
                data = args.get("data", [])
                headers = args.get("headers")
                fmt = args.get("format", "csv")
                return _excel_create(data, headers, fmt)
            elif action == "read":
                content = args.get("content", "")
                fmt = args.get("format", "csv")
                return json.dumps(_excel_read(content, fmt), indent=2, ensure_ascii=False)
            elif action == "analyze":
                data = args.get("data", [])
                headers = args.get("headers")
                return json.dumps(_excel_analyze(data, headers), indent=2, ensure_ascii=False)
            return "Excel actions: create, read, analyze"

        if app == "powerpoint" or app == "ppt":
            if action == "create":
                title = args.get("title", "Presentation")
                slides = args.get("slides", [])
                return _ppt_create(title, slides)
            elif action == "parse":
                content = args.get("content", "")
                return json.dumps(_ppt_from_markdown(content), indent=2, ensure_ascii=False)
            return "PowerPoint actions: create, parse"

        if app == "pdf":
            return (
                "PDF operations are handled by the 'pdf_processing' skill. "
                "Use: skill=pdf_processing, action=extract/merge/split"
            )

        if app == "email":
            return (
                "Email operations are handled by the 'email' skill. "
                "Use: skill=email, action=send/read/template"
            )

        if app == "list":
            return (
                "Office Suite applications:\n"
                "  word: create, read\n"
                "  excel: create, read, analyze\n"
                "  powerpoint: create, parse\n"
                "  pdf: (use pdf_processing skill)\n"
                "  email: (use email skill)"
            )

        return (
            f"Unknown app '{app}'. Supported: word, excel, powerpoint, pdf, email, list\n"
            'Example: {"app": "word", "action": "create", "title": "My Doc", "sections": [...]}'
        )

    except Exception as e:
        return f"Office suite error: {e}"
