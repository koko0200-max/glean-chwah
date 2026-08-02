"""MinerUParser — 高保真文档解析后端（基于 MinerU 官方 Python API）。

本模块以"可选依赖"方式接入 MinerU（mineru 包）：
- 当运行环境已安装 mineru 时，MinerUParser 可作为高保真解析后端，
  将 PDF / 图片等文档转换为 Markdown，并附带页数、表格数、公式数等元数据。
- 当 mineru 未安装时，import 失败会被捕获，available 标志置为 False，
  调用方可通过 parse_document(...) 自动降级到既有轻量 parser。

所有字符串字面量使用 ASCII 直引号，docstring 使用中文。
"""

from __future__ import annotations

import logging
import re
import tempfile
import time
from pathlib import Path

from gleanchwah.document.loader import DocLoader
from gleanchwah.document.parser import DocParser
from gleanchwah.document.types import (
    DocumentResult,
    FormulaData,
    TableData,
)

logger = logging.getLogger(__name__)


class MinerUUnavailableError(RuntimeError):
    """MinerU 解析引擎不可用（未安装 mineru 包）时抛出的明确异常。"""

    pass


class MinerUParser:
    """基于 MinerU 的高保真文档解析器。

    MinerU 为可选依赖：构造时尝试 import mineru 包，成功则 available 为 True。
    解析失败时不会抛出底层异常，而是返回一个携带 error 字段的 DocumentResult，
    便于调用方统一处理。仅当引擎本身不可用时，parse 才会显式抛出异常。

    Args:
        backend: 解析后端选择，可选 "auto" / "vlm" / "pipeline" / "txt" / "ocr"。
            "auto" 表示由 MinerU 自动判断文本或 OCR 模式。
    """

    # MinerU do_parse 接受的 parse_method 取值
    _ALLOWED_METHODS = {"auto", "txt", "ocr", "vlm", "pipeline"}

    def __init__(self, backend: str = "auto") -> None:
        self.backend = backend
        self.loader = DocLoader()
        self.available = self._probe()

    # ------------------------------------------------------------------
    # 可用性与探测
    # ------------------------------------------------------------------
    def _probe(self) -> bool:
        """探测 mineru 包是否可导入。"""
        try:
            import mineru  # noqa: F401

            return True
        except ImportError:
            logger.info("mineru 未安装，MinerUParser 不可用，将走降级路径")
            return False

    def is_available(self) -> bool:
        """返回解析引擎是否可用。

        Returns:
            可用返回 True，否则返回 False。
        """
        return self.available

    def _parse_method(self) -> str:
        """将 backend 映射到 MinerU 的 parse_method 参数。"""
        if self.backend in self._ALLOWED_METHODS:
            return self.backend
        return "auto"

    # ------------------------------------------------------------------
    # 对外解析接口
    # ------------------------------------------------------------------
    def parse(self, path) -> DocumentResult:
        """解析单个文档文件。

        当引擎不可用时抛出 MinerUUnavailableError；可用时若解析过程出错，
        返回带 error 字段的 DocumentResult 而非抛出异常。

        Args:
            path: 文档文件路径（str 或 Path）。

        Returns:
            与 document/types.py 兼容的 DocumentResult。
        """
        if not self.available:
            raise MinerUUnavailableError(
                "MinerU 解析引擎不可用：未安装 mineru 包。"
                "请使用 'pip install mineru' 安装，或改用 parse_document(...)"
                "以自动降级到内置轻量 parser。"
            )

        start = time.monotonic()
        error = self.loader.validate(path)
        if error:
            return DocumentResult(error=error, duration_ms=0)

        try:
            result = self._parse_impl(path)
        except Exception as e:  # 兜底：任何意外错误都转为 error 结果
            logger.error("MinerU 解析失败: %s", e)
            result = DocumentResult(error=f"MinerU parse error: {e}", duration_ms=0)

        result.duration_ms = (time.monotonic() - start) * 1000
        return result

    def _parse_impl(self, path) -> DocumentResult:
        """执行真实解析并组装 DocumentResult。"""
        src = Path(path)
        pdf_bytes = self.loader.read_raw(path)
        result = DocumentResult()

        with tempfile.TemporaryDirectory() as out_dir:
            # 唯一与 mineru 直接交互的入口，便于测试时替换
            self._run_mineru(pdf_bytes, out_dir, src.name)
            md_path = self._find_markdown(out_dir, src.stem)
            if md_path is None:
                result.error = "MinerU 未生成 Markdown 输出"
                return result
            markdown = md_path.read_text(encoding="utf-8", errors="replace")
            # 临时目录仍存活，图片目录此刻存在，用于真实页数探测
            result.pages = self._count_pages(out_dir, markdown)

        result.markdown = markdown
        result.text = DocParser._strip_markdown(markdown)
        result.tables = self._extract_tables(markdown)
        result.formulas = self._extract_formulas(markdown)
        result.word_count = len(result.text)
        result.language = self.loader.detect_language(result.text)
        result.metadata = {
            "engine": "mineru",
            "backend": self.backend,
            "file_name": src.name,
            "page_count": result.pages,
            "table_count": len(result.tables),
            "formula_count": len(result.formulas),
        }
        return result

    # ------------------------------------------------------------------
    # 与 mineru 的交互（可测试替换点）
    # ------------------------------------------------------------------
    def _run_mineru(self, pdf_bytes: bytes, out_dir: str, name: str) -> None:
        """调用 MinerU 的官方 Python API 生成解析产物。

        使用 mineru.cli.client.do_parse 将文档解析到 out_dir。
        具体参数随 MinerU 版本略有差异，本方法仅做最小必要调用，
        其余异常由上层 parse 兜底。

        Args:
            pdf_bytes: 文档原始字节。
            out_dir: 输出目录。
            name: 文件名（含后缀）。
        """
        from mineru.cli.client import do_parse

        do_parse(
            output_dir=out_dir,
            pdf_file_names=[name],
            pdf_bytes_list=[pdf_bytes],
            parse_method=self._parse_method(),
        )

    # ------------------------------------------------------------------
    # 输出解析辅助
    # ------------------------------------------------------------------
    def _find_markdown(self, out_dir: str, stem: str) -> Path | None:
        """在输出目录中查找生成的 Markdown 文件。"""
        exact = list(Path(out_dir).rglob(f"{stem}.md"))
        if exact:
            return exact[0]
        any_md = list(Path(out_dir).rglob("*.md"))
        return any_md[0] if any_md else None

    def _count_pages(self, out_dir: str, markdown: str) -> int:
        """估算页数：优先用 images 目录中的图片数量，否则按分页标记估算。"""
        imgs = list(Path(out_dir).rglob("images/*.png"))
        if imgs:
            return len(imgs)
        breaks = markdown.count("<!-- PageBreak -->")
        return max(1, breaks)

    @staticmethod
    def _extract_tables(markdown: str) -> list[TableData]:
        """从 Markdown 中启发式提取表格，返回 TableData 列表。"""
        tables: list[TableData] = []
        lines = markdown.splitlines()
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            if line.startswith("|") and line.endswith("|"):
                block = [line]
                j = i + 1
                while j < len(lines) and lines[j].strip().startswith("|"):
                    block.append(lines[j].strip())
                    j += 1
                cols = block[0].count("|") - 1 if block else 0
                tables.append(
                    TableData(
                        caption=f"Table {len(tables) + 1}",
                        rows=len(block),
                        cols=cols,
                        page=0,
                    )
                )
                i = j
            else:
                i += 1
        return tables

    @staticmethod
    def _extract_formulas(markdown: str) -> list[FormulaData]:
        """从 Markdown 中提取公式（块级 $$ 与行内 $），返回 FormulaData 列表。"""
        formulas: list[FormulaData] = []
        blocks = re.findall(r"\$\$(.*?)\$\$", markdown, re.DOTALL)
        for latex in blocks:
            formulas.append(FormulaData(latex=latex.strip(), page=0))
        inline = re.findall(r"(?<!\$)\$(?!\$)(.+?)(?<!\$)\$(?!\$)", markdown)
        for latex in inline:
            formulas.append(FormulaData(latex=latex.strip(), page=0))
        return formulas


# ----------------------------------------------------------------------
# 模块级便捷入口：优先 MinerU，否则降级到既有 parser
# ----------------------------------------------------------------------
def parse_document(path, prefer_mineru: bool = True) -> DocumentResult:
    """解析文档，优先使用 MinerU，不可用时自动降级到内置 parser。

    Args:
        path: 文档文件路径。
        prefer_mineru: 为 True 时优先尝试 MinerU；为 False 时直接使用内置 parser。

    Returns:
        与 document/types.py 兼容的 DocumentResult。
    """
    if prefer_mineru:
        mineru_parser = MinerUParser()
        if mineru_parser.is_available():
            return mineru_parser.parse(path)

    # 降级路径：复用既有轻量解析入口
    return DocParser().process_file(path)
