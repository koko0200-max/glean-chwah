#!/usr/bin/env python
"""[优化版] 检查关键 API 模块的导出和签名.

改进点：
  - 完整异常堆栈（不仅 Exception.message）
  - CLI 参数：可指定模块列表
  - JSON 输出
  - 验证类是否存在的方法

用法::

    python scripts/check_apis.py                # 检查默认 5 个模块
    python scripts/check_apis.py --json         # JSON 输出
    python scripts/check_apis.py --module JWT    # 只检查 JWT
"""

from __future__ import annotations

import argparse
import inspect
import json
import sys
import traceback
from pathlib import Path

DEFAULT_MODULES = [
    ("JWT", "gleanchwah.security.jwt", "JWTManager"),
    ("SQL_GEN", "gleanchwah.engine.sql_gen", "SQLGenerator"),
    ("FTS", "gleanchwah.data.fts_tokenizer", "FTSTokenizer"),
    ("SUBPROCESS", "gleanchwah.security.safe_subprocess", "SafeSubprocess"),
    ("USER_MGR", "gleanchwah.multi_tenant.users", "UserManager"),
]


def check_module(label: str, mod_path: str, cls_name: str) -> dict:
    """检查单个模块的 API。

    Returns:
        {
            "label": ...,
            "module": ...,
            "class": ...,
            "status": "ok" | "missing_module" | "missing_class" | "error",
            "methods": [{"name": ..., "signature": ...}],
            "error": "..." (if status != ok)
        }
    """
    result: dict = {
        "label": label,
        "module": mod_path,
        "class": cls_name,
        "status": "ok",
        "methods": [],
    }
    try:
        mod = __import__(mod_path, fromlist=[cls_name])
    except ImportError as e:
        result["status"] = "missing_module"
        result["error"] = f"ImportError: {e}"
        return result
    except Exception as e:
        result["status"] = "error"
        result["error"] = f"{type(e).__name__}: {e}"
        result["traceback"] = traceback.format_exc()
        return result

    try:
        cls = getattr(mod, cls_name)
    except AttributeError:
        result["status"] = "missing_class"
        result["error"] = f"Module {mod_path} has no class {cls_name!r}"
        return result

    for name, method in inspect.getmembers(cls, predicate=inspect.isfunction):
        if name.startswith("_"):
            continue
        try:
            sig = str(inspect.signature(method))
        except (ValueError, TypeError):
            sig = "(?)"
        result["methods"].append({"name": name, "signature": sig})

    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="检查关键 API 模块的导出")
    parser.add_argument("--module", "-m", action="append",
                       help="只检查指定 label（可多次指定）")
    parser.add_argument("--json", action="store_true", help="JSON 输出")
    parser.add_argument("--root", type=Path,
                       default=Path(__file__).resolve().parent.parent,
                       help="项目根目录")
    args = parser.parse_args()

    sys.path.insert(0, str(args.root))

    # 过滤模块
    modules = DEFAULT_MODULES
    if args.module:
        modules = [m for m in DEFAULT_MODULES if m[0] in args.module]
        if not modules:
            print(f"未找到匹配的模块: {args.module}")
            print(f"可用 label: {[m[0] for m in DEFAULT_MODULES]}")
            return 1

    results: list[dict] = []
    failed = 0
    for label, mod_path, cls_name in modules:
        results.append(check_module(label, mod_path, cls_name))

    # 输出
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for r in results:
            print(f"\n=== {r['label']} ===")
            if r["status"] != "ok":
                print(f"  [{r['status'].upper()}] {r.get('error', '')}")
                if "traceback" in r:
                    print("  Traceback:")
                    for line in r["traceback"].splitlines()[-5:]:
                        print(f"    {line}")
                failed += 1
                continue
            for m in r["methods"]:
                print(f"  {m['name']}{m['signature']}")

    return 1 if failed > 0 else 0


if __name__ == "__main__":
    sys.exit(main())