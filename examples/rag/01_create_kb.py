"""Create a knowledge base for RAG retrieval.

Demonstrates: ``KBConfig`` + ``KBManager.create_kb()/list_kbs()/get_kb()``.
Expected output: the new KB's name and the list of all KBs.

Run (needs RAG extras):
    pip install chromadb sentence-transformers
    python examples/rag/01_create_kb.py
"""

from gleanchwah.rag import KBManager
from gleanchwah.rag.types import KBConfig


def main() -> None:
    # Configure chunking + retrieval defaults for this manager.
    config = KBConfig(
        name="default",
        chunk_size=500,          # characters per chunk
        chunk_overlap=50,        # sliding-window overlap
        embedding_model="BAAI/bge-small-zh-v1.5",
        use_hybrid_search=True,  # vector + BM25 with RRF fusion
        top_k=5,
        rerank=True,
    )
    kbm = KBManager(config=config)

    # Create a named knowledge base (idempotent-ish: re-running may
    # simply return/replace the same collection depending on backend).
    kb = kbm.create_kb(
        "product-docs",
        description="Product manuals and FAQ for the support bot",
    )
    print(f"Created KB: {kb.name} — {kb.description}")

    # Enumerate everything this manager knows about.
    print("\nAll knowledge bases:")
    for item in kbm.list_kbs():
        print(f"- {item.name}: {item.chunk_count} chunks ({item.description})")

    # Fetch a single KB by name.
    fetched = kbm.get_kb("product-docs")
    print(f"\nget_kb -> {fetched.name!r}, chunks={fetched.chunk_count}")


if __name__ == "__main__":
    try:
        main()
        print("✅ 01_create_kb finished")
    except ImportError as exc:
        print(f"❌ Missing dependency: {exc}")
        print("Hint: pip install chromadb sentence-transformers")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
