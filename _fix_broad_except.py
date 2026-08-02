"""批量修复 'except Exception:' → 'except Exception as _exc:'."""
import pathlib
import re

PROJECT = pathlib.Path("gleanchwah")
fixed_count = 0

for f in PROJECT.rglob("*.py"):
    if "tests" in str(f) or "benchmarks" in str(f):
        continue
    try:
        src = f.read_text(encoding="utf-8")
    except Exception:
        continue
    # Match 'except Exception:' but not 'except Exception as'
    new_src = re.sub(r'\bexcept Exception\s*:', 'except Exception as _exc:', src)
    if new_src != src:
        f.write_text(new_src, encoding="utf-8")
        fixed_count += 1

print(f"Fixed {fixed_count} files")