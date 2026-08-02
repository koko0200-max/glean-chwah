"""分析覆盖率JSON并生成模块级摘要."""
import json
from collections import defaultdict

with open("coverage_full.json", encoding="utf-8") as f:
    data = json.load(f)

files = data["files"]
module_stats = defaultdict(lambda: {"lines": 0, "missing": 0})

for fpath, info in files.items():
    parts = fpath.replace("\\", "/").split("/")
    if len(parts) >= 2 and parts[0] == "gleanchwah":
        module = parts[1] if len(parts) > 2 else "root"
        if module in ("tests", "benchmarks", "ui_dist"):
            continue
        module_stats[module]["lines"] += info["summary"]["num_statements"]
        module_stats[module]["missing"] += info["summary"]["missing_lines"]

print("=== Test Coverage by Module ===")
print(f"{'Module':<30s} {'Lines':>8s} {'Missing':>8s} {'Coverage':>10s}")
print("-" * 60)
total_lines = 0
total_missing = 0
for mod in sorted(module_stats.keys()):
    s = module_stats[mod]
    cov = (s["lines"] - s["missing"]) / s["lines"] * 100 if s["lines"] else 0
    print(f"{mod:<30s} {s['lines']:>8d} {s['missing']:>8d} {cov:>9.1f}%")
    total_lines += s["lines"]
    total_missing += s["missing"]

print("-" * 60)
overall = (total_lines - total_missing) / total_lines * 100 if total_lines else 0
print(f"{'TOTAL':<30s} {total_lines:>8d} {total_missing:>8d} {overall:>9.1f}%")

# Find files with 0% coverage
print("\n=== Files with 0% Coverage (non-test, >20 lines) ===")
zero_cov = []
for fpath, info in files.items():
    parts = fpath.replace("\\", "/").split("/")
    if "tests" in parts or "benchmarks" in parts:
        continue
    num = info["summary"]["num_statements"]
    missing = info["summary"]["missing_lines"]
    if num > 20 and missing == num:
        zero_cov.append((fpath, num))

zero_cov.sort(key=lambda x: -x[1])
for fpath, num in zero_cov[:20]:
    print(f"  {num:>5d} lines  {fpath}")
print(f"  ... total: {len(zero_cov)} files with 0% coverage")