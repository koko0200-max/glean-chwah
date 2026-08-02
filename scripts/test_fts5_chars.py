"""Test which ASCII characters cause FTS5 MATCH errors."""
import sqlite3

db = sqlite3.connect(':memory:')
db.execute("CREATE VIRTUAL TABLE t USING fts5(c, tokenize='unicode61')")
db.execute("INSERT INTO t VALUES ('hello world test')")

problematic = []
safe = []
for i in range(33, 127):
    ch = chr(i)
    try:
        q = f'hello{ch}world'
        db.execute('SELECT * FROM t WHERE c MATCH ?', (q,))
        safe.append(ch)
    except Exception as e:
        problematic.append((ch, hex(i), str(e)[:80]))

print(f"=== Problematic chars: {len(problematic)} ===")
for ch, hx, err in problematic:
    print(f"  {repr(ch):6s} ({hx}): {err}")

print(f"\n=== Safe chars: {len(safe)} ===")
print("  " + " ".join(safe))

# Also test: what if we wrap each token in double-quotes (phrase query)?
print("\n=== Phrase-quoted test ===")
for i in range(33, 127):
    ch = chr(i)
    try:
        q = f'"hello{ch}world"'
        db.execute('SELECT * FROM t WHERE c MATCH ?', (q,))
    except Exception as e:
        print(f"  {repr(ch):6s} ({hex(i)}): {str(e)[:80]}")
print("  (phrase-quoted: all passed)")
