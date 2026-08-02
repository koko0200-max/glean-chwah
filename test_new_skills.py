"""Smoke test for 11 community-ported skills.

Each test calls execute() with minimal valid args and checks:
1. No exception is raised
2. Return value is a non-empty string
3. Return value does not start with "❌" (error marker)
"""

from __future__ import annotations

import asyncio
import json
import sys
import traceback
from pathlib import Path

# Ensure the project root is importable
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from gleanchwah.skills.builtin import (
    code_review,
    content_creation,
    data_analysis,
    data_cleanser,
    deep_research,
    git_workflow,
    infographic_gen,
    prompt_engineering,
    text_humanizer,
    web_inspector,
    workflow_builder,
)

SKILLS = [
    ("deep_research", deep_research),
    ("data_analysis", data_analysis),
    ("data_cleanser", data_cleanser),
    ("code_review", code_review),
    ("git_workflow", git_workflow),
    ("content_creation", content_creation),
    ("infographic_gen", infographic_gen),
    ("text_humanizer", text_humanizer),
    ("prompt_engineering", prompt_engineering),
    ("web_inspector", web_inspector),
    ("workflow_builder", workflow_builder),
]

# ── test fixtures ──────────────────────────────────────────────

SAMPLE_CSV = """name,age,salary,department,join_date
Alice,30,12000,Engineering,2023-01-15
Bob,25,8000,Sales,2023-03-20
Charlie,35,15000,Engineering,2022-06-01
Alice,30,12000,Engineering,2023-01-15
Diana,28,9500,Marketing,2023-07-10
Eve,,7500,Sales,2023-02-28
Frank,45,25000,Engineering,2020-01-01
Grace,32,11000,Marketing,2022-11-05
"""

SAMPLE_PY = '''import os

def hello(name):
    password = "secret123"
    print("Hello " + name)
    return name

eval("1+1")

class MyClass:
    pass
'''

SAMPLE_TEXT_ZH = """总之，随着人工智能的发展，我们应该注意到这不仅是一项技术，更是一种变革。首先，我们需要理解核心概念。其次，我们要掌握实践方法。最后，综上所述，AI将改变一切。"""

SAMPLE_TEXT_EN = """In conclusion, as we all know, in today's digital age, it is worth noting that AI is important. Let's dive in. It's not just about technology, it's about people. At the end of the day, leveraging AI seamlessly will unlock new possibilities."""

# ── per-skill test cases ───────────────────────────────────────

async def test_deep_research():
    return await deep_research.execute(
        {"topic": "大语言模型在企业办公中的应用", "depth": "quick", "max_rounds": 1},
        {},
    )

async def test_data_analysis():
    csv_path = PROJECT_ROOT / "_test_sample.csv"
    csv_path.write_text(SAMPLE_CSV, encoding="utf-8")
    result = await data_analysis.execute(
        {"file_path": str(csv_path), "analysis_type": "full", "value_column": "salary"},
        {},
    )
    try:
        csv_path.unlink()
    except Exception:
        pass
    return result

async def test_data_cleanser():
    csv_path = PROJECT_ROOT / "_test_dirty.csv"
    csv_path.write_text(SAMPLE_CSV, encoding="utf-8")
    result = await data_cleanser.execute(
        {"file_path": str(csv_path), "drop_duplicates": True, "drop_empty_rows": True},
        {},
    )
    return result

async def test_code_review():
    py_path = PROJECT_ROOT / "_test_sample.py"
    py_path.write_text(SAMPLE_PY, encoding="utf-8")
    result = await code_review.execute(
        {"file_path": str(py_path), "severity_filter": "low"},
        {},
    )
    try:
        py_path.unlink()
    except Exception:
        pass
    return result

async def test_git_workflow():
    return await git_workflow.execute(
        {"action": "status", "repo_path": str(PROJECT_ROOT)},
        {},
    )

async def test_content_creation():
    return await content_creation.execute(
        {"action": "ideate", "topic": "数据驱动决策", "keywords": ["BI", "可视化"]},
        {},
    )

async def test_infographic_gen():
    return await infographic_gen.execute(
        {
            "template": "metric_card",
            "title": "2026 Q3 销售概览",
            "subtitle": "核心指标一览",
            "metrics": {"总营收": "¥1.2亿", "同比增长": "+18%", "客户数": "3,540", "满意度": "94%"},
            "output_format": "html",
        },
        {},
    )

async def test_text_humanizer():
    return await text_humanizer.execute(
        {"text": SAMPLE_TEXT_ZH, "language": "zh", "intensity": "aggressive"},
        {},
    )

async def test_prompt_engineering():
    return await prompt_engineering.execute(
        {"action": "create", "task": "分析销售数据并生成报告", "template_type": "chain_of_thought",
         "role": "数据分析师", "constraints": ["使用中文", "包含图表建议"], "output_format": "Markdown报告"},
        {},
    )

async def test_web_inspector():
    return await web_inspector.execute(
        {"action": "headers", "url": "https://www.baidu.com", "timeout": 10},
        {},
    )

async def test_workflow_builder():
    return await workflow_builder.execute(
        {"action": "list_templates"},
        {},
    )

TEST_FUNCS = {
    "deep_research": test_deep_research,
    "data_analysis": test_data_analysis,
    "data_cleanser": test_data_cleanser,
    "code_review": test_code_review,
    "git_workflow": test_git_workflow,
    "content_creation": test_content_creation,
    "infographic_gen": test_infographic_gen,
    "text_humanizer": test_text_humanizer,
    "prompt_engineering": test_prompt_engineering,
    "web_inspector": test_web_inspector,
    "workflow_builder": test_workflow_builder,
}

# ── runner ─────────────────────────────────────────────────────

async def main():
    print("=" * 70)
    print("  GleanChwah Community-Ported Skills — Smoke Test")
    print("  11 skills × 1 test case each")
    print("=" * 70)
    print()

    passed = 0
    failed = 0
    skipped = 0

    for name, _module in SKILLS:
        func = TEST_FUNCS.get(name)
        if not func:
            print(f"  ⚠️  {name:25s}  SKIP — no test defined")
            skipped += 1
            continue

        try:
            result = await func()
            if not result or not isinstance(result, str):
                print(f"  ❌ {name:25s}  FAIL — return is empty or not str")
                failed += 1
            elif result.strip().startswith("❌"):
                # Some skills return error messages for expected reasons
                # (e.g. network timeout). Mark as soft-fail.
                short = result.strip().split("\n")[0][:80]
                print(f"  ⚠️  {name:25s}  SOFT-FAIL — {short}")
                failed += 1
            else:
                # Show first line as proof
                first_line = result.strip().split("\n")[0][:80]
                print(f"  ✅ {name:25s}  PASS — {first_line}")
                passed += 1
        except Exception:
            tb = traceback.format_exc().split("\n")
            # Get the last meaningful line
            err_line = next((l.strip() for l in reversed(tb) if l.strip()), "unknown")
            print(f"  ❌ {name:25s}  ERROR — {err_line}")
            failed += 1

    print()
    print("-" * 70)
    print(f"  Result: {passed} passed, {failed} failed, {skipped} skipped / {len(SKILLS)} total")
    print("-" * 70)

    # Also verify workflow_builder can create + validate a custom workflow
    print()
    print("  Bonus: workflow_builder end-to-end test")
    try:
        wf_result = await workflow_builder.execute({
            "action": "create",
            "name": "test_pipeline",
            "description": "test workflow",
            "steps": [
                {"id": "step1", "skill": "data_analysis", "inputs": ["file_path"]},
                {"id": "step2", "skill": "infographic_gen", "depends_on": ["step1"]},
            ],
            "variables": ["file_path"],
        }, {})
        if "✅" in wf_result or "Workflow created" in wf_result:
            print("  ✅ workflow_builder.create         PASS")
            passed += 1
        else:
            print(f"  ⚠️  workflow_builder.create         SOFT-FAIL")
            failed += 1
    except Exception:
        print(f"  ❌ workflow_builder.create         ERROR")
        failed += 1

    try:
        val_result = await workflow_builder.execute({
            "action": "validate",
            "workflow": {
                "steps": [
                    {"id": "a", "skill": "web_search"},
                    {"id": "b", "skill": "code_review", "depends_on": ["a"]},
                ]
            }
        }, {})
        if "✅" in val_result:
            print("  ✅ workflow_builder.validate        PASS")
            passed += 1
        else:
            print(f"  ⚠️  workflow_builder.validate        SOFT-FAIL")
            failed += 1
    except Exception:
        print(f"  ❌ workflow_builder.validate        ERROR")
        failed += 1

    # Test prompt_engineering.optimize
    try:
        opt_result = await prompt_engineering.execute({
            "action": "optimize",
            "prompt": "write something nice about AI",
        }, {})
        if "Optimization" in opt_result or "优化" in opt_result or "Optimized" in opt_result:
            print("  ✅ prompt_engineering.optimize      PASS")
            passed += 1
        else:
            print(f"  ⚠️  prompt_engineering.optimize      SOFT-FAIL")
            failed += 1
    except Exception:
        print(f"  ❌ prompt_engineering.optimize      ERROR")
        failed += 1

    # Test text_humanizer report mode
    try:
        rep_result = await text_humanizer.execute({
            "text": SAMPLE_TEXT_EN,
            "language": "en",
            "report": True,
        }, {})
        if "Analysis" in rep_result or "AI" in rep_result:
            print("  ✅ text_humanizer.report            PASS")
            passed += 1
        else:
            print(f"  ⚠️  text_humanizer.report            SOFT-FAIL")
            failed += 1
    except Exception:
        print(f"  ❌ text_humanizer.report            ERROR")
        failed += 1

    # Test infographic markdown output
    try:
        md_result = await infographic_gen.execute({
            "template": "metric_card",
            "title": "Test",
            "metrics": {"A": 100, "B": 200},
            "output_format": "markdown",
        }, {})
        if "|" in md_result and "Test" in md_result:
            print("  ✅ infographic_gen.markdown         PASS")
            passed += 1
        else:
            print(f"  ⚠️  infographic_gen.markdown         SOFT-FAIL")
            failed += 1
    except Exception:
        print(f"  ❌ infographic_gen.markdown         ERROR")
        failed += 1

    print()
    print("-" * 70)
    print(f"  Final: {passed} passed, {failed} failed, {skipped} skipped")
    print("-" * 70)

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
