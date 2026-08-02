"""Natural language → SQL with schema awareness.

Demonstrates: ``SQLGenerator.generate()``. Without a model_factory it
falls back to safe template-based generation; with one it uses the LLM.
Dangerous statements (DROP/DELETE/...) are always blocked by validation.
Expected output: generated SQL + confidence for two queries.

Run (no API key needed for template mode):
    python examples/analytics/02_sql_generation.py
"""

from gleanchwah.engine.sql_gen import SQLGenerator

# Schema format: table_name → {"columns": [...], "description": str}
SCHEMA = {
    "shortages": {
        "columns": ["base", "product", "month", "shortage_rate", "qty"],
        "description": "Monthly material shortage rates per base/product",
    },
    "bases": {
        "columns": ["base_id", "name", "region"],
        "description": "Production base dimension table",
    },
}


def main() -> None:
    # Template mode — no LLM needed. Pass model_factory=ModelFactory(...)
    # to enable LLM-backed generation with the same interface.
    gen = SQLGenerator(schema=SCHEMA)

    queries = [
        "最近三个月缺口率最高的5个基地",
        "show average shortage_rate by product",
    ]
    for q in queries:
        result = gen.generate(q, table="shortages")
        print(f"\nNL : {q}")
        print(f"SQL: {result.sql}")
        print(f"     confidence={result.confidence:.2f} "
              f"validated={result.validated} tables={result.tables_used}")
        if result.error:
            print(f"     error: {result.error}")

    # Validation demo: destructive SQL is rejected.
    bad = gen.generate("drop the shortages table please", table="shortages")
    print(f"\nDestructive request -> validated={bad.validated} "
          f"error={bad.error!r}")


if __name__ == "__main__":
    try:
        main()
        print("\n✅ 02_sql_generation finished")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
