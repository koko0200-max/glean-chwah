"""查找并修复所有 'except Exception:' (无as变量名)的实例."""
import ast
import pathlib

PROJECT = pathlib.Path("gleanchwah")
results = []

for f in PROJECT.rglob("*.py"):
    if "tests" in str(f) or "benchmarks" in str(f):
        continue
    try:
        src = f.read_text(encoding="utf-8")
        tree = ast.parse(src, filename=str(f))
    except Exception:
        continue
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and isinstance(node.type, ast.Name) and node.type.id == "Exception" and not node.name:
            results.append((str(f), node.lineno))

results.sort()
print(f"Found {len(results)} 'except Exception:' without 'as' variable:")
for fpath, line in results:
    print(f"  {fpath}:{line}")