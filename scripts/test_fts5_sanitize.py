"""Comprehensive test for the new FTS5 query sanitization."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from gleanchwah.core.memory import _sanitize_fts5_query

# ── Test cases ─────────────────────────────────────────────────────────────

tests = [
    # (input, description)
    ("hello world", "simple English"),
    ("What is 15% of 240?", "percentage and question mark"),
    ("Calculate $10,000 at 5%", "dollar sign and percent"),
    ("Translate 'good morning'", "single quotes"),
    ("Query: SELECT name FROM t WHERE x='val'", "SQL with special chars"),
    ("Find emails: info@example.com", "email address with @"),
    ("Match regex: [a-z]+@[0-9]{2,4}", "regex with brackets and braces"),
    ("Q1=100 & Q2=150 | Q3=120", "equals, ampersand, pipe"),
    ("Price < $50 > $20", "angle brackets and dollar"),
    ("path\\to\\file.txt", "backslashes"),
    ("code`inline`here", "backticks"),
    ("a;b:c,d.e/f~g^h*i+j", "all safe-ish punctuation"),
    ("日本語テスト", "Japanese"),
    ("中文搜索测试", "Chinese"),
    ("混合 Chinese and English 混合", "mixed CJK and ASCII"),
    ("", "empty string"),
    ("   ", "whitespace only"),
    ("!@#$%^&*(){}[]|\\:;\"'<>?`~-=", "all 28 problematic chars"),
    ("hello\"world", "embedded double-quote"),
    ("a" * 200, "very long single token"),
    (" ".join(f"word{i}" for i in range(100)), "100 tokens (should cap at 64)"),
    ("重复 重复 重复 words", "duplicate tokens"),
    ("SELECT * FROM t WHERE id IN (1,2,3) AND name LIKE '%test%'", "complex SQL"),
    ("用户输入: admin' OR '1'='1", "SQL injection attempt"),
    ("price >= $1,000.00 && discount <= 50%", "comparison operators"),
]

print("=" * 70)
print("  FTS5 Query Sanitization Test")
print("=" * 70)

passed = 0
failed = 0

for query, desc in tests:
    try:
        result = _sanitize_fts5_query(query)
        # Verify the result is safe by actually running it against FTS5
        import sqlite3
        db = sqlite3.connect(':memory:')
        db.execute("CREATE VIRTUAL TABLE t USING fts5(c, tokenize='unicode61')")
        db.execute("INSERT INTO t VALUES ('hello world test')")
        
        if result:
            db.execute('SELECT * FROM t WHERE c MATCH ?', (result,))
        
        status = "PASS"
        passed += 1
    except Exception as e:
        status = f"FAIL: {e}"
        failed += 1
    
    # Truncate for display
    q_display = query[:50] + "..." if len(query) > 50 else query
    r_display = result[:60] + "..." if len(result) > 60 else result
    print(f"  [{status:4s}] {desc:40s} → {r_display}")

print("=" * 70)
print(f"  Results: {passed} passed, {failed} failed")
print("=" * 70)

# ── Edge case: verify token cap ────────────────────────────────────────────
long_query = " ".join(f"word{i}" for i in range(100))
result = _sanitize_fts5_query(long_query)
token_count = result.count('"') // 2  # each token has 2 double-quotes
print(f"\nToken cap test: 100 input tokens → {token_count} output tokens (limit: 64)")
assert token_count <= 64, f"Token cap failed: {token_count} > 64"
print("  PASS")

# ── Edge case: dedup ───────────────────────────────────────────────────────
dup_result = _sanitize_fts5_query("重复 重复 重复 words")
dup_tokens = dup_result.split()
print(f"\nDedup test: '重复 重复 重复 words' → {dup_tokens}")
assert len(dup_tokens) == 2, f"Dedup failed: {len(dup_tokens)} tokens (expected 2: 重复, words)"
print("  PASS")

print("\nAll tests passed!" if failed == 0 else f"\n{failed} tests failed!")
