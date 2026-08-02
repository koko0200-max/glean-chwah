"""GleanChwah PPTX Export Engine — SVG → native PowerPoint DrawingML converter.

Based on PPT Master (https://github.com/hugohe3/ppt-master, MIT License).

Architecture:
    OLAP Data → Chart Engine (SVG) → Report Generator → ppt_export.to_pptx() → native .pptx
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

try:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Inches, Pt

    HAS_PPTX = True
except ImportError:
    HAS_PPTX = False


class PPTXExporter:
    """将 GleanChwah 报告导出为原生 PowerPoint (.pptx) 文件。

    与 GleanChwah Report Generator 和 Chart Engine 协作：
    - report_generator 生成结构化数据（文本 + SVG 图表路径）
    - PPTXExporter 将数据转换为原生 DrawingML 对象
    - 输出可编辑的 .pptx 文件（非图片）
    """

    def __init__(self, template_path: str | Path | None = None):
        self.template_path = Path(template_path) if template_path else None
        self.prs = None
        self._check_deps()

    def _check_deps(self):
        if not HAS_PPTX:
            raise ImportError(
                "python-pptx is required for PPTX export. Install with: pip install python-pptx"
            )

    def create_presentation(self, title: str = "GleanChwah Report"):
        """创建新的演示文稿。"""
        if self.template_path and self.template_path.exists():
            self.prs = Presentation(str(self.template_path))
        else:
            self.prs = Presentation()
            self.prs.slide_width = Inches(13.333)  # 16:9
            self.prs.slide_height = Inches(7.5)
        logger.info("Created presentation: %s", title)
        return self.prs

    def add_title_slide(self, title: str, subtitle: str = ""):
        """添加标题页。"""
        layout = self.prs.slide_layouts[0]
        slide = self.prs.slides.add_slide(layout)
        slide.shapes.title.text = title
        if subtitle and len(slide.placeholders) > 1:
            slide.placeholders[1].text = subtitle
        return slide

    def add_content_slide(self, title: str, content: list[dict[str, Any]]):
        """添加内容页，支持文本块和图片/SVG 混排。

        content 格式:
            {"type": "text", "text": "段落", "level": 0}
            {"type": "image", "path": "/path/to/chart.svg"}
            {"type": "table", "headers": [...], "rows": [[...], ...]}
        """
        layout = self.prs.slide_layouts[1]
        slide = self.prs.slides.add_slide(layout)
        slide.shapes.title.text = title

        left = Inches(0.5)
        top = Inches(1.5)
        width = Inches(12.333)
        height = Inches(5.5)
        textbox = slide.shapes.add_textbox(left, top, width, height)
        tf = textbox.text_frame
        tf.word_wrap = True

        for item in content:
            if item["type"] == "text":
                p = tf.add_paragraph()
                p.text = item["text"]
                p.level = item.get("level", 0)
            elif item["type"] == "image":
                img_path = item["path"]
                if Path(img_path).exists():
                    pic_left = Inches(item.get("left", 1))
                    pic_top = Inches(item.get("top", 1.5))
                    slide.shapes.add_picture(
                        img_path,
                        pic_left,
                        pic_top,
                        width=Inches(item.get("width", 6)),
                        height=Inches(item.get("height", 4)),
                    )
        return slide

    def add_chart_slide(self, title: str, svg_path: str, description: str = ""):
        """添加图表页——嵌入 SVG 图表及其说明。"""
        layout = self.prs.slide_layouts[5]
        slide = self.prs.slides.add_slide(layout)

        left = Inches(0.5)
        txBox = slide.shapes.add_textbox(left, Inches(0.3), Inches(12), Inches(0.8))
        p = txBox.text_frame.paragraphs[0]
        p.text = title
        p.font.size = Pt(28)
        p.font.bold = True

        if Path(svg_path).exists():
            slide.shapes.add_picture(
                svg_path,
                Inches(1),
                Inches(1.3),
                width=Inches(11),
                height=Inches(5),
            )

        if description:
            txBox2 = slide.shapes.add_textbox(Inches(0.5), Inches(6.5), Inches(12), Inches(0.8))
            p2 = txBox2.text_frame.paragraphs[0]
            p2.text = description
            p2.font.size = Pt(14)
            p2.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
        return slide

    def add_table_slide(self, title: str, headers: list[str], rows: list[list[str]]):
        """添加数据表格页。"""
        layout = self.prs.slide_layouts[5]
        slide = self.prs.slides.add_slide(layout)

        txBox = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(12), Inches(0.8))
        p = txBox.text_frame.paragraphs[0]
        p.text = title
        p.font.size = Pt(24)
        p.font.bold = True

        num_rows = len(rows) + 1
        num_cols = len(headers)
        table_shape = slide.shapes.add_table(
            num_rows,
            num_cols,
            Inches(0.5),
            Inches(1.3),
            Inches(12.333),
            Inches(5.5),
        )
        table = table_shape.table

        for i, h in enumerate(headers):
            cell = table.cell(0, i)
            cell.text = h
            for paragraph in cell.text_frame.paragraphs:
                paragraph.font.bold = True
                paragraph.font.size = Pt(12)

        for r, row in enumerate(rows):
            for c, val in enumerate(row):
                table.cell(r + 1, c).text = str(val)

        return slide

    def save(self, output_path: str | Path):
        """保存 .pptx 文件。"""
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.prs.save(str(path))
        logger.info("Presentation saved: %s (%.1f MB)", path, path.stat().st_size / 1024 / 1024)
        return path


def to_pptx(
    report_data: dict[str, Any],
    output_path: str | Path,
    template: str | Path | None = None,
) -> Path:
    """便捷函数：将 GleanChwah 报告数据导出为 PPTX。"""
    exporter = PPTXExporter(template)
    exporter.create_presentation(report_data.get("title", "Report"))
    exporter.add_title_slide(
        report_data.get("title", "GleanChwah Report"),
        report_data.get("subtitle", ""),
    )
    sections = report_data.get("sections", [])
    for section in sections:
        st = section.get("type", "content")
        if st == "chart":
            exporter.add_chart_slide(
                section.get("title", ""),
                section.get("svg_path", ""),
                section.get("description", ""),
            )
        elif st == "table":
            exporter.add_table_slide(
                section.get("title", ""), section.get("headers", []), section.get("rows", [])
            )
        else:
            exporter.add_content_slide(section.get("title", ""), section.get("content", []))
    return exporter.save(output_path)
