"""Scan all project .md files for known error patterns.

Checks:
1. Old version: 0.4.0 / 0.3.0 / 0.1.0 (should be 0.9.2)
2. Old model name: deepseek-chat (should be deepseek-v4-flash)
3. Old brand names: zhizhou / cowagent / ZHIZHOU / COWAGENT / 智舟 / CowAgent
4. Wrong git URL: gitee.com/koko0200/gleanchwah.git (should be glean-chwah)
5. Wrong env vars: LLM_PROVIDER= / LLM_API_KEY= / DEEPSEEK_API_KEY= / DEEPSEEK_MODEL= (without GLEANCHWAH_ prefix)
6. Wrong test count: 719 / 388
7. Wrong file count: "200 个" / "200个"
8. Wrong line count: 38,000
9. Wrong API count: "48 个端点" / "48 端点" / "48 个 REST" (should be 92)
10. Wrong UI component count: "18 组件"
11. Wrong env prefix in .env.example files
"""

import re
from pathlib import Path

root = Path(__file__).resolve().parent.parent

# Patterns: (regex, description, severity)
PATTERNS = [
    # Old version
    (r"\b0\.4\.0\b", "旧版本号 0.4.0 (应为 0.9.2)", "high"),
    (r"\b0\.3\.0\b", "旧版本号 0.3.0", "medium"),
    (r"\bv0\.1\.0\b", "旧版本号 v0.1.0", "low"),
    # Old model name
    (r"deepseek-chat", "旧模型名 deepseek-chat (应为 deepseek-v4-flash)", "high"),
    # Old brand names
    (r"\bzhizhou\b", "旧品牌名 zhizhou", "high"),
    (r"\bcowagent\b", "旧品牌名 cowagent", "high"),
    (r"\bZHIZHOU\b", "旧品牌名 ZHIZHOU", "high"),
    (r"\bCOWAGENT\b", "旧品牌名 COWAGENT", "high"),
    (r"智舟", "旧品牌名 智舟", "high"),
    (r"CowAgent", "旧品牌名 CowAgent", "high"),
    # Wrong git URL
    (
        r"gitee\.com/koko0200/gleanchwah\.git",
        "错误Git URL gleanchwah.git (应为 glean-chwah.git)",
        "high",
    ),
    # Wrong env vars (without GLEANCHWAH_ prefix)
    (r"(?<!GLEANCHWAH_)LLM_PROVIDER=", "环境变量 LLM_PROVIDER= 缺少 GLEANCHWAH_ 前缀", "high"),
    (r"(?<!GLEANCHWAH_)LLM_API_KEY=", "环境变量 LLM_API_KEY= 缺少 GLEANCHWAH_ 前缀", "high"),
    (r"(?<!GLEANCHWAH_)LLM_MODEL=", "环境变量 LLM_MODEL= 缺少 GLEANCHWAH_ 前缀", "high"),
    (r"(?<!GLEANCHWAH_)LLM_BASE_URL=", "环境变量 LLM_BASE_URL= 缺少 GLEANCHWAH_ 前缀", "high"),
    (r"(?<!GLEANCHWAH_)DEEPSEEK_API_KEY=", "旧环境变量 DEEPSEEK_API_KEY=", "high"),
    (r"(?<!GLEANCHWAH_)DEEPSEEK_MODEL=", "旧环境变量 DEEPSEEK_MODEL=", "high"),
    (r"(?<!GLEANCHWAH_)DEEPSEEK_BASE_URL=", "旧环境变量 DEEPSEEK_BASE_URL=", "high"),
    (r"(?<!GLEANCHWAH_)API_PORT=", "环境变量 API_PORT= 缺少 GLEANCHWAH_ 前缀", "high"),
    (r"(?<!GLEANCHWAH_)API_HOST=", "环境变量 API_HOST= 缺少 GLEANCHWAH_ 前缀", "high"),
    (r"(?<!GLEANCHWAH_)MINERU_\w+=", "环境变量 MINERU_*= 缺少 GLEANCHWAH_ 前缀", "high"),
    (r"(?<!GLEANCHWAH_)LANGFUSE_\w+=", "环境变量 LANGFUSE_*= 缺少 GLEANCHWAH_ 前缀", "high"),
    (
        r"(?<!GLEANCHWAH_)PHOENIX_COLLECTOR_ENDPOINT=",
        "环境变量 PHOENIX_COLLECTOR_ENDPOINT= 缺少 GLEANCHWAH_ 前缀",
        "high",
    ),
    (r"(?<!GLEANCHWAH_)CHAOS_MODE=", "环境变量 CHAOS_MODE= 缺少 GLEANCHWAH_ 前缀", "high"),
    (r"ZHIZHOU_", "旧品牌名 ZHIZHOU_", "high"),
    # Wrong test count
    (r"\b719\b.*测试", "旧测试用例数 719 (应为 725)", "medium"),
    (r"测试.*\b719\b", "旧测试用例数 719 (应为 725)", "medium"),
    (r"\b388\b", "旧测试数 388 (应为 722)", "medium"),
    # Wrong file/line counts
    (r"38[,，]000", "旧行数 38,000 (应为 36,000)", "medium"),
    (r"~38[,，]?000", "旧行数 ~38,000", "medium"),
    # Wrong API count
    (r"48\s*个?\s*(端点|REST)", "旧API端点数 48 (应为 92)", "medium"),
    # Wrong UI component count
    (r"18\s*个?\s*组件", "旧UI组件数 18 (应为 14)", "medium"),
    # Wrong env var prefix in instructions
    (r"cp \.env\.example \.env\b(?!.*GLEANCHWAH)", "可能缺少 GLEANCHWAH_ 前缀说明", "low"),
]

# Files to skip
SKIP_DIRS = {"node_modules", "__pycache__", ".pytest_cache", "archive"}
SKIP_FILES = {
    "scripts/fix_readme.py",
    "scripts/check_codebase.py",
    "scripts/fix_codebase_issues.py",
    # Historical documents legitimately contain old versions / brand names.
    "CHANGELOG.md",
    "EVALUATION_v0.5.0.md",
    "docs/PANORAMIC_DEEP_EVALUATION_v0.7.0_final.md",
    "ROADMAP.md",
    "docs/REQUIREMENTS.md",
}

results = []

for md in sorted(root.rglob("*.md")):
    rel = md.relative_to(root).as_posix()

    # Skip archived docs
    if any(skip in str(md) for skip in SKIP_DIRS):
        continue

    if rel in SKIP_FILES:
        continue

    try:
        text = md.read_text(encoding="utf-8")
    except Exception:
        continue

    for pattern, desc, severity in PATTERNS:
        for match in re.finditer(pattern, text):
            line_num = text[: match.start()].count("\n") + 1
            line = text.splitlines()[line_num - 1].strip()[:120]
            results.append(
                {
                    "file": rel,
                    "line": line_num,
                    "severity": severity,
                    "desc": desc,
                    "match": match.group()[:50],
                    "context": line,
                }
            )

# Also check .env.example* files
for env_file in [
    root / ".env.example",
    root / ".env.example.docker",
    root / "deploy" / "env.example",
]:
    if env_file.exists():
        rel = env_file.relative_to(root).as_posix()
        text = env_file.read_text(encoding="utf-8")
        for pattern, desc, severity in PATTERNS:
            for match in re.finditer(pattern, text):
                line_num = text[: match.start()].count("\n") + 1
                line = text.splitlines()[line_num - 1].strip()[:120]
                results.append(
                    {
                        "file": rel,
                        "line": line_num,
                        "severity": severity,
                        "desc": desc,
                        "match": match.group()[:50],
                        "context": line,
                    }
                )

# Print results
print(f"扫描完成: 检查 {len(PATTERNS)} 种错误模式\n")

if not results:
    print("✓ 未发现任何错误！")
else:
    # Group by severity
    high = [r for r in results if r["severity"] == "high"]
    medium = [r for r in results if r["severity"] == "medium"]
    low = [r for r in results if r["severity"] == "low"]

    print(f"共发现 {len(results)} 处问题:\n")
    print(f"  高优先级: {len(high)}")
    print(f"  中优先级: {len(medium)}")
    print(f"  低优先级: {len(low)}")

    for sev, label in [("high", "高"), ("medium", "中"), ("low", "低")]:
        items = [r for r in results if r["severity"] == sev]
        if not items:
            continue
        print(f"\n{'=' * 60}")
        print(f"  {label}优先级 ({len(items)} 处)")
        print(f"{'=' * 60}")

        # Group by file
        by_file = {}
        for r in items:
            by_file.setdefault(r["file"], []).append(r)

        for fname in sorted(by_file.keys()):
            print(f"\n  📄 {fname}")
            for r in by_file[fname]:
                print(f"    L{r['line']}: [{r['desc']}]")
                print(f"           {r['context']}")
