"""Heavy dependency installer — on-demand install of optional heavy packages.

Usage:
    python -m gleanchwah.scripts.install_deps [group]

Groups:
    all       — Install everything below
    ml        — torch + sentence-transformers (ML features)
    vector    — chromadb (vector store, ~500MB)
    rag       — chromadb + sentence-transformers + bm25 (RAG knowledge base)
    doc       — mineru + torch (document parsing, ~2GB)
    forecaster — statsmodels + prophet (forecasting)

When no group is specified, prints status of all groups.
"""

from __future__ import annotations

import importlib
import subprocess
import sys

# ── Dependency manifest ───────────────────────────────────────────────────

DEP_GROUPS: dict[str, dict[str, str | list[str]]] = {
    "basic": {
        "packages": ["markdown"],
        "imports": ["markdown"],
        "label": "📝 轻量文档依赖 (markdown)",
        "size_hint": "~200KB",
    },
    "ml": {
        "packages": ["torch", "sentence-transformers"],
        "imports": ["torch", "sentence_transformers"],
        "label": "⚡ ML 引擎 (torch + sentence-transformers)",
        "size_hint": "~2GB",
    },
    "vector": {
        "packages": ["chromadb>=1.5"],
        "imports": ["chromadb"],
        "label": "📊 向量存储 (chromadb)",
        "size_hint": "~500MB",
    },
    "rag": {
        "packages": ["chromadb>=1.5", "sentence-transformers>=2.5", "rank-bm25>=0.2"],
        "imports": ["chromadb", "sentence_transformers"],
        "label": "🧠 RAG 知识库 (chromadb + sentence-transformers + bm25)",
        "size_hint": "~2.5GB",
    },
    "doc": {
        "packages": ["magic-pdf[full]>=0.7"],
        "imports": [],
        "label": "📄 文档解析后端 (MinerU — 经隔离客户端 subprocess/REST 接入, 核心不 import magic_pdf)",
        "size_hint": "~2.5GB (含 torch, 仅用于可选 sidecar/CLI)",
    },
    "forecaster": {
        "packages": ["statsmodels>=0.14", "prophet>=1.1"],
        "imports": ["statsmodels", "prophet"],
        "label": "📈 时序预测增强 (statsmodels + prophet)",
        "size_hint": "~300MB",
    },
}

DEP_GROUPS["all"] = {
    "packages": sum(
        (DEP_GROUPS[g]["packages"] for g in ["basic", "ml", "vector", "rag", "doc", "forecaster"]),
        start=[],
    ),
    "imports": [],
    "label": "🧰 所有可选依赖",
    "size_hint": "~7.8GB",
}


def check_group(group: str) -> tuple[bool, list[str]]:
    """Check if all imports for a group are available. Returns (ok, missing)."""
    info = DEP_GROUPS.get(group)
    if not info:
        return False, [f"Unknown group: {group}"]

    missing = []
    for mod in info["imports"]:
        try:
            importlib.import_module(mod)
        except ImportError:
            missing.append(mod)
    return len(missing) == 0, missing


def install_group(group: str, yes: bool = False) -> bool:
    """Install a dependency group. Returns True on success."""
    info = DEP_GROUPS.get(group)
    if not info:
        print(f"❌ Unknown group: {group}")
        return False

    packages = info["packages"]
    if not packages:
        return True

    # Already installed?
    ok, _ = check_group(group)
    if ok:
        print(f"✅ [{group}] 已全部安装")
        return True

    size = info.get("size_hint", "")
    print(f"\n📦 正在安装: {info['label']} ({size})")
    print(f"   包: {' '.join(packages)}\n")

    if not yes:
        response = input("  继续安装? [Y/n] ").strip().lower()
        if response not in ("", "y", "yes"):
            print("  ⏭️  已取消")
            return False

    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install"] + packages,
            capture_output=False,
            text=True,
        )
        if result.returncode == 0:
            print(f"\n✅ [{group}] 安装成功")
            return True
        else:
            print(f"\n❌ [{group}] 安装失败 (code={result.returncode})")
            return False
    except Exception as e:
        print(f"\n❌ [{group}] 安装异常: {e}")
        return False


def show_status() -> None:
    """Show installation status of all groups."""
    print("═══ 可选依赖状态 ═══\n")

    total_ok = 0
    total_groups = 0

    for group, info in DEP_GROUPS.items():
        if group == "all":
            continue
        ok, missing = check_group(group)
        status = "✅ 就绪" if ok else "❌ 未安装"
        detail = f"  (缺: {', '.join(missing)})" if missing else ""
        _size = info.get("size_hint", "")
        print(f"  {status}  {info['label']} {detail}")
        total_groups += 1
        if ok:
            total_ok += 1

    print(f"\n  已就绪: {total_ok}/{total_groups}")
    print("  总容量: ~5.3GB (完全安装)")


def main() -> None:
    """CLI entry point."""
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    flags = set(a for a in sys.argv[1:] if a.startswith("-"))

    yes = "-y" in flags or "--yes" in flags

    if not args or args[0] == "status":
        show_status()
        return

    for group in args:
        if group in DEP_GROUPS:
            install_group(group, yes=yes)
        else:
            print(f"❌ Unknown group: {group}")
            print(f"   可用: {', '.join(DEP_GROUPS.keys())}")


if __name__ == "__main__":
    main()
