"""pdf_processing - Merge, split, extract pages from PDFs"""

skill_meta = {
    "name": "pdf_processing",
    "description": "Merge, split, extract pages from PDF files",
    "category": "doc",
    "version": "1.0.0",
}

import os  # noqa: E402


async def execute(args: dict, context: dict) -> str:
    action = args.get("action", "info")
    path = args.get("path", "")
    paths = args.get("paths", [])
    output = args.get("output", "output.pdf")
    pages = args.get("pages", "")
    try:
        # Try PyMuPDF first
        import fitz

        if action == "info":
            if not os.path.exists(path):
                return f"File not found: {path}"
            doc = fitz.open(path)
            info = f"File: {path}\nPages: {doc.page_count}\nSize: {os.path.getsize(path)} bytes"
            doc.close()
            return info
        elif action == "merge":
            doc = fitz.open()
            for p in paths:
                sub = fitz.open(p)
                doc.insert_pdf(sub)
                sub.close()
            doc.save(output)
            doc.close()
            return f"✅ Merged {len(paths)} files → {output}"
        elif action == "extract":
            if not os.path.exists(path):
                return f"File not found: {path}"
            doc = fitz.open(path)
            page_nums = [int(p.strip()) for p in pages.split(",") if p.strip()]
            out = fitz.open()
            for pn in page_nums:
                if 0 <= pn < doc.page_count:
                    out.insert_pdf(doc, from_page=pn, to_page=pn)
            out.save(output)
            doc.close()
            out.close()
            return f"✅ Extracted {len(page_nums)} pages → {output}"
        elif action == "watermark":
            doc = fitz.open(path)
            for page in doc:
                rect = page.rect
                page.insert_text(
                    (rect.width // 4, rect.height // 2),
                    args.get("text", "DRAFT"),
                    fontsize=48,
                    rotate=45,
                    color=(0.8, 0.8, 0.8),
                )
            doc.save(output)
            doc.close()
            return f"✅ Watermarked → {output}"
        else:
            return f"Unknown action: {action}. Try: info/merge/extract/watermark"
    except ImportError:
        return "PyMuPDF not installed. Run: pip install PyMuPDF"
    except Exception as e:
        return f"PDF error: {e}"
