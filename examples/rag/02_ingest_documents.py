"""Ingest documents into a knowledge base.

Demonstrates: ``KBManager.add_file()`` (pdf/docx/md/txt via DocParser)
and ``add_text()`` for raw strings, plus ``get_chunk_count()``.
Expected output: number of chunks ingested from a file and a string.

Run (needs RAG extras):
    pip install chromadb sentence-transformers
    python examples/rag/02_ingest_documents.py
"""

import tempfile
from pathlib import Path

from gleanchwah.rag import KBManager
from gleanchwah.rag.types import KBConfig

SAMPLE_MD = """# GleanChwah FAQ

## What is GleanChwah?
GleanChwah is a universal AI agent framework with skills, memory,
RAG and a learning loop.

## How do I install it?
Run `pip install -e .` inside the repository, then `gleanchwah chat`.
"""


def main() -> None:
    kbm = KBManager(config=KBConfig(chunk_size=300, chunk_overlap=30))
    kbm.create_kb("faq", description="Demo FAQ knowledge base")

    # 1. Ingest a file. Supported: .md/.txt natively; .pdf/.docx when the
    #    corresponding parser extras are installed.
    with tempfile.TemporaryDirectory() as tmp:
        md_path = Path(tmp) / "faq.md"
        md_path.write_text(SAMPLE_MD, encoding="utf-8")

        n_file = kbm.add_file(md_path, kb_name="faq",
                              extra_metadata={"origin": "faq.md"})
        print(f"add_file  -> {n_file} chunks from {md_path.name}")

    # 2. Ingest a raw string (e.g. a chat transcript or scraped page).
    n_text = kbm.add_text(
        "GleanChwah supports DeepSeek, OpenAI and Ollama providers.",
        kb_name="faq",
        metadata={"origin": "inline-note"},
    )
    print(f"add_text  -> {n_text} chunks")

    # 3. Verify what's stored.
    total = kbm.get_chunk_count("faq")
    print(f"KB 'faq' now holds {total} chunks")


if __name__ == "__main__":
    try:
        main()
        print("✅ 02_ingest_documents finished")
    except ImportError as exc:
        print(f"❌ Missing dependency: {exc}")
        print("Hint: pip install chromadb sentence-transformers")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
