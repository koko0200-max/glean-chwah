"""doc_processing - Read, write, and convert DOCX, PDF, MD, HTML documents."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

skill_meta = {
    "name": "doc_processing",
    "description": "Read/write/convert DOCX/PDF/MD/HTML documents",
    "category": "document",
    "version": "1.0.0",
}


def _check_python_docx() -> bool:
    try:
        import docx  # noqa: F401

        return True
    except ImportError:
        return False


async def execute(args: dict, context: dict) -> str:
    """Process documents: read, write, or convert between formats.

    Supported actions (args["action"]):
      - read          read a document and return its text content
      - write         write content to a document file
      - convert       convert from one format to another

    Additional args:
      - path          file path (read/write/convert)
      - content       text content to write (write action)
      - output_path   output path (convert action)
      - source_format / target_format  (convert action, e.g. "md" -> "html")
    """
    action = args.get("action", "read")
    path = args.get("path", "")
    logger = context.get("logger")
    if logger:
        logger.debug("doc_processing: action=%s path=%s", action, path)

    try:
        if action == "read":
            return _read_document(path, logger)
        elif action == "write":
            content = args.get("content", "")
            output_path = args.get("output_path", path)
            return _write_document(output_path, content, args.get("format", ""), logger)
        elif action == "convert":
            return _convert_document(args, logger)
        else:
            return f"❌ Unknown action '{action}'. Supported: read, write, convert"
    except Exception as e:
        return f"❌ doc_processing error: {e}"


def _read_document(path: str, logger: Any) -> str:
    if not os.path.exists(path):
        return f"❌ File not found: {path}"

    ext = Path(path).suffix.lower()
    try:
        reader = _DOC_READERS.get(ext)
        if reader is None:
            return f"❌ Unsupported file extension: {ext}"
        return reader(path, logger)
    except Exception as e:
        return f"❌ Error reading {path}: {e}"


def _read_docx(path: str, logger: Any) -> str:
    if not _check_python_docx():
        return "❌ python-docx not installed. Run: pip install python-docx"
    import docx

    doc = docx.Document(path)
    return "\n".join(p.text for p in doc.paragraphs)


def _read_text_file(path: str, logger: Any) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def _read_pdf(path: str, logger: Any) -> str:
    for extractor in (_extract_pdf_pypdf2, _extract_pdf_pypdf, _extract_pdf_pdftotext):
        result = extractor(path, logger)
        if result is not None:
            return result
    return "❌ No PDF reader available. Install: pip install pypdf or PyPDF2"


def _extract_pdf_pypdf2(path: str, logger: Any) -> str | None:
    try:
        import PyPDF2

        text = []
        with open(path, "rb") as f:
            reader = PyPDF2.PdfReader(f)
            for page in reader.pages:
                text.append(page.extract_text() or "")
        return "\n".join(text)
    except ImportError:
        logger.debug("Non-critical error in doc_processing", exc_info=True)
        return None


def _extract_pdf_pypdf(path: str, logger: Any) -> str | None:
    try:
        import pypdf

        text = []
        with open(path, "rb") as f:
            pdf_reader = pypdf.PdfReader(f)
            for pdf_page in pdf_reader.pages:
                if pdf_page is not None:
                    text.append(pdf_page.extract_text() or "")
        return "\n".join(text)
    except ImportError:
        logger.debug("Non-critical error in doc_processing", exc_info=True)
        return None


def _extract_pdf_pdftotext(path: str, logger: Any) -> str | None:
    try:
        result = subprocess.run(
            ["pdftotext", path, "-"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode == 0:
            return result.stdout
        return f"❌ pdftotext failed: {result.stderr}"
    except FileNotFoundError:
        return None


_DOC_READERS = {
    ".docx": _read_docx,
    ".md": _read_text_file,
    ".html": _read_text_file,
    ".pdf": _read_pdf,
    ".txt": _read_text_file,
    ".csv": _read_text_file,
    ".json": _read_text_file,
    ".yaml": _read_text_file,
    ".yml": _read_text_file,
    ".xml": _read_text_file,
}


def _write_document(path: str, content: str, fmt: str, logger: Any) -> str:
    ext = fmt.lower() if fmt else Path(path).suffix.lower().lstrip(".")
    path_lower = path.lower()

    try:
        if ext == "docx" or path_lower.endswith(".docx"):
            if not _check_python_docx():
                return "❌ python-docx not installed. Run: pip install python-docx"
            import docx

            doc = docx.Document()
            for line in content.split("\n"):
                doc.add_paragraph(line)
            doc.save(path)
            return f"✅ Wrote {len(content)} chars to {path}"

        elif (
            ext == "md"
            or path_lower.endswith(".md")
            or ext == "html"
            or path_lower.endswith((".html", ".htm"))
            or ext in ("txt", "csv", "json", "yaml", "yml", "xml")
        ):
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            return f"✅ Wrote {len(content)} chars to {path}"

        else:
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            return f"✅ Wrote {len(content)} chars to {path} (detected as text)"

    except Exception as e:
        return f"❌ Error writing {path}: {e}"


def _convert_document(args: dict, logger: Any) -> str:
    path = args.get("path", "")
    output_path = args.get("output_path", "")
    target_format = args.get("target_format", "")

    if not path or not os.path.exists(path):
        return f"❌ Input file not found: {path}"
    if not output_path:
        return "❌ output_path is required for convert action"

    ext = Path(path).suffix.lower()
    target = (
        target_format.lower() if target_format else Path(output_path).suffix.lower().lstrip(".")
    )

    try:
        key = (ext, target)
        converter = _DOC_CONVERTERS.get(key)
        if converter is None:
            return f"❌ Conversion from {ext} to {target} not supported"
        return converter(path, output_path)
    except Exception as e:
        return f"❌ Conversion error: {e}"


def _convert_md_to_html(path: str, output_path: str) -> str:
    with open(path, encoding="utf-8") as f:
        md_text = f.read()
    try:
        import markdown as _md
    except ImportError:
        return "❌ MD↔HTML 转换需要 'markdown' 包，请安装：pip install gleanchwah[doc]"
    html = _md.markdown(md_text, extensions=["fenced_code", "tables"])
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)
    return f"✅ Converted {path} → {output_path}"


def _convert_html_to_md(path: str, output_path: str) -> str:
    try:
        from html2text import HTML2Text

        with open(path, encoding="utf-8") as f:
            html_text = f.read()
        h = HTML2Text()
        md_text = h.handle(html_text)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(md_text)
        return f"✅ Converted {path} → {output_path}"
    except ImportError:
        return "❌ html2text not installed. Run: pip install html2text"


def _convert_docx_to_md(path: str, output_path: str) -> str:
    if not _check_python_docx():
        return "❌ python-docx not installed. Run: pip install python-docx"
    import docx

    doc = docx.Document(path)
    md_lines = [p.text for p in doc.paragraphs]
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n\n".join(md_lines))
    return f"✅ Converted {path} → {output_path}"


def _convert_md_to_docx(path: str, output_path: str) -> str:
    if not _check_python_docx():
        return "❌ python-docx not installed. Run: pip install python-docx"
    import docx

    with open(path, encoding="utf-8") as f:
        md_text = f.read()
    doc = docx.Document()
    for line in md_text.split("\n"):
        doc.add_paragraph(line)
    doc.save(output_path)
    return f"✅ Converted {path} → {output_path}"


_DOC_CONVERTERS = {
    (".md", "html"): _convert_md_to_html,
    (".md", ".html"): _convert_md_to_html,
    (".html", "md"): _convert_html_to_md,
    (".html", ".md"): _convert_html_to_md,
    (".htm", "md"): _convert_html_to_md,
    (".htm", ".md"): _convert_html_to_md,
    (".docx", "md"): _convert_docx_to_md,
    (".docx", ".md"): _convert_docx_to_md,
    (".md", "docx"): _convert_md_to_docx,
    (".md", ".docx"): _convert_md_to_docx,
}
