"""Hybrid retrieval — semantic vectors + BM25 full-text search.

Demonstrates: ``KBManager.search()`` which combines vector similarity
and BM25 keyword matching (RRF fusion), optionally reranked.
Expected output: top chunks with scores for two different queries.

Run (needs RAG extras):
    pip install chromadb sentence-transformers
    python examples/rag/03_semantic_search.py
"""

from gleanchwah.rag import KBManager
from gleanchwah.rag.types import KBConfig

DOCS = [
    "GleanChwah agents crystallize successful workflows into reusable skills.",
    "The learning loop tracks execution traces and evaluates them for signals.",
    "Expert kits bundle skills for roles like data analyst and developer.",
    "The OLAP engine supports drill, slice, dice, pivot and ranking.",
    "Plugins extend GleanChwah with new skills and event handlers.",
]


def main() -> None:
    kbm = KBManager(config=KBConfig(use_hybrid_search=True, top_k=3))
    kbm.create_kb("handbook", description="Framework handbook snippets")

    # Seed a few short documents.
    for i, doc in enumerate(DOCS):
        kbm.add_text(doc, kb_name="handbook", metadata={"doc_id": i})
    kbm.rebuild_bm25_index("handbook")  # make FTS index match the data

    # 1. Semantic-style query (no exact keyword overlap needed).
    for query in ("How does the framework learn from experience?",
                  "pivot table analytics"):
        result = kbm.search(query, kb_name="handbook", top_k=3, hybrid=True)
        print(f"\nQuery: {query!r}  [{result.method}, "
              f"{result.total_time_ms:.0f} ms]")
        for chunk in result.chunks:
            print(f"  score={chunk.score:.3f}  {chunk.text[:70]}")


if __name__ == "__main__":
    try:
        main()
        print("\n✅ 03_semantic_search finished")
    except ImportError as exc:
        print(f"❌ Missing dependency: {exc}")
        print("Hint: pip install chromadb sentence-transformers")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
