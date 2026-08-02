"""架构质量评估: 循环依赖检测 + 模块依赖图."""
import ast
import collections
import pathlib

PROJECT = pathlib.Path("gleanchwah")

def extract_imports(filepath):
    """提取文件的所有gleanchwah内部导入."""
    imports = set()
    try:
        tree = ast.parse(filepath.read_text(encoding="utf-8"), filename=str(filepath))
    except Exception:
        return imports
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("gleanchwah"):
                    imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("gleanchwah"):
            imports.add(node.module)
    return imports

def get_module_name(filepath):
    """将文件路径转为模块名."""
    rel = filepath.relative_to(PROJECT.parent)
    parts = list(rel.with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)

def get_top_module(module_name):
    """获取顶层模块名."""
    parts = module_name.split(".")
    if len(parts) >= 2:
        return parts[1]
    return "root"

# 构建依赖图
dependencies = collections.defaultdict(set)
all_modules = set()

for f in PROJECT.rglob("*.py"):
    if "tests" in str(f) or "benchmarks" in str(f):
        continue
    mod = get_module_name(f)
    if not mod.startswith("gleanchwah"):
        continue
    top_mod = get_top_module(mod)
    all_modules.add(top_mod)
    for imp in extract_imports(f):
        imp_top = get_top_module(imp)
        if imp_top != top_mod and imp_top != "root":
            dependencies[top_mod].add(imp_top)

# 打印模块依赖关系
print("=== Module Dependency Graph ===")
for mod in sorted(all_modules):
    deps = sorted(dependencies.get(mod, set()))
    if deps:
        print(f"  {mod} → {', '.join(deps)}")

# 检测循环依赖
print("\n=== Circular Dependency Detection ===")
def find_cycles(graph):
    cycles = []
    visited = set()
    def dfs(node, path):
        if node in path:
            cycle = path[path.index(node):] + [node]
            cycles.append(cycle)
            return
        if node in visited:
            return
        visited.add(node)
        for dep in graph.get(node, set()):
            dfs(dep, path + [node])
    for node in graph:
        visited.clear()
        dfs(node, [])
    return cycles

cycles = find_cycles(dependencies)
if cycles:
    seen = set()
    unique_cycles = []
    for c in cycles:
        key = tuple(sorted(c))
        if key not in seen:
            seen.add(key)
            unique_cycles.append(c)
    print(f"  Found {len(unique_cycles)} circular dependencies:")
    for c in unique_cycles[:10]:
        print(f"    {' → '.join(c)}")
else:
    print("  No circular dependencies found!")

# 模块扇入扇出分析
print("\n=== Module Fan-in/Fan-out ===")
fan_in = collections.Counter()
fan_out = collections.Counter()
for mod, deps in dependencies.items():
    fan_out[mod] = len(deps)
    for dep in deps:
        fan_in[dep] += 1

print(f"{'Module':<25s} {'Fan-in':>7s} {'Fan-out':>8s}")
print("-" * 42)
for mod in sorted(all_modules):
    print(f"{mod:<25s} {fan_in[mod]:>7d} {fan_out[mod]:>8d}")

# 最依赖的模块 (高扇出)
print("\n  High fan-out (most dependencies):")
for mod, count in fan_out.most_common(5):
    print(f"    {mod}: {count}")

# 最被依赖的模块 (高扇入)
print("\n  High fan-in (most depended upon):")
for mod, count in fan_in.most_common(5):
    print(f"    {mod}: {count}")