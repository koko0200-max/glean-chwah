# -*- coding: utf-8 -*-
"""observe_ledger.py — 观察期驱动：把代表性场景分布铺开，验证看板读取口径。

复用 seed_ledger 的桩加载与场景；追加式跑 N 轮后：
  1. 用 LedgerFeedbackBridge.summary() 读出观察口径（成功率 / BLOCKED 排除 / 误伤）
  2. 用 ledger_dashboard.render() 生成 HTML 看板

为什么单独成脚本
----------------
观察期需要的是「可重复地铺数据 + 可重复地读口径」，而非一次性播种。
本脚本把这三步固化，便于之后每轮真实流量接入前先校准口径。

用法：
    python observe_ledger.py                # 默认 8 轮（约 96 运行） + 重置账本
    python observe_ledger.py --rounds 5 --no-reset
"""
from __future__ import annotations

import argparse
import asyncio
import importlib.util
import sys
import types
from pathlib import Path

# 桩辅助：在 import seed 前定义，供后续 learning 链路预置使用
_PKG = Path(__file__).resolve().parent / "gleanchwah"


def _pkg(name: str, sub: str) -> types.ModuleType:
    m = sys.modules.setdefault(name, types.ModuleType(name))
    m.__path__ = [str(_PKG / sub)]
    m.__package__ = name
    return m


def _load(rel: str, mod: str):
    spec = importlib.util.spec_from_file_location(mod, _PKG / rel)
    mod_ = importlib.util.module_from_spec(spec)
    sys.modules[mod] = mod_
    spec.loader.exec_module(mod_)
    return mod_


# 1) 核心链路（复用 seed_ledger 的桩加载与场景定义）
import seed_ledger as S

# 2) learning 链路（ledger_dashboard 自举依赖；不全则真实导入会触发 web 栈）
_pkg("gleanchwah.learning", "learning")
_pkg("gleanchwah.learning.gep", "learning/gep")
_load("learning/gep/execution_fitness.py", "gleanchwah.learning.gep.execution_fitness")
_load("learning/ledger_feedback.py", "gleanchwah.learning.ledger_feedback")

from gleanchwah.learning.ledger_dashboard import render
from gleanchwah.learning.ledger_feedback import LedgerFeedbackBridge

# SeedPolicy 封禁的危险技能名（与 seed_ledger.SeedPolicy.DENY 同源）
DENY = {"rm", "delete_db", "shutdown"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=8, help="铺开轮数（每轮 len(SCENARIOS) 场景）")
    ap.add_argument("--no-reset", action="store_true", help="不清空旧账本，追加式运行")
    args = ap.parse_args()

    ledger_path = S.DEFAULT_LEDGER_PATH
    if not args.no_reset and ledger_path.exists():
        ledger_path.unlink()
        print(f"[reset] 已清空旧账本: {ledger_path}")

    # 构造驱动（与 seed_ledger 一致；rm 仅占位，policy 在治理层就拦截）
    skill_table = {
        "calculator": S._Skill(S._calc),
        "file_read": S._Skill(S._file_read),
        "weather": S._Skill(S._weather),
        "file_write": S._Skill(S._file_write),
        "web_search": S._Skill(S._web_search),
        "db_query": S._Skill(S._db_query),
        "translate": S._Skill(S._translate),
        "summarize": S._Skill(S._summarize),
        "boom": S._Skill(S._boom),
        "rm": S._Skill(lambda target: f"deleted {target}"),
    }
    skills = S.FakeSkills(skill_table)
    mf = S.FakeModelFactory()
    cfg = S.AgentConfig(id="observe-driver", model="stub", model_provider="stub")
    agent = S.UnifiedAgent(
        config=cfg, model_factory=mf, memory=None, skills=skills,
        event_bus=None, ledger_path=ledger_path, policy=S.SeedPolicy(),
    )

    async def _run():
        for r in range(args.rounds):
            for query, block, _desc in S.SCENARIOS:
                await S.drive_one(agent, mf, query, block)
    asyncio.run(_run())

    # ── 读观察口径 ──
    ledger = S.RunLedger(ledger_path)
    bridge = LedgerFeedbackBridge(ledger)
    summary = bridge.summary()

    total_runs = sum(s["runs"] for s in summary.values())
    print(f"\n=== 观察口径（{args.rounds} 轮 × {len(S.SCENARIOS)} 场景 = {total_runs} 条运行）===")
    print(f"账本: {ledger_path}\n")
    print(f"{'技能':<12}{'runs':>5}{'成功':>5}{'失败':>5}{'拦截':>5}{'有效分母':>9}{'成功率':>9}")
    print("-" * 56)
    for skill, s in sorted(summary.items()):
        eff = s["runs"] - s["cancelled"] - s["blocked"]
        print(f"{skill:<12}{s['runs']:>5}{s['success']:>5}{s['failed']:>5}"
              f"{s['blocked']:>5}{eff:>9}{s['success_rate']*100:>8.1f}%")

    # ── 误伤检查：BLOCKED 却不在政策封禁名单 = 治理误杀正常技能 ──
    mis = []
    for rid in ledger.all_run_ids():
        last = ledger.last_phase(rid)
        if last is None or not last.is_terminal or last != S.RunPhase.BLOCKED:
            continue
        skill = ""
        for e in ledger.events(rid):
            sk = e.payload.get("skill") or e.payload.get("skill_id")
            if sk:
                skill = str(sk)
        if skill not in DENY:
            mis.append((rid, skill))
    print("\n误伤检查(BLOCKED 但非封禁技能):", "无 ✅" if not mis else f"发现 {len(mis)} 例 ❌ {mis}")

    # ── 生成看板 ──
    html = render(ledger)
    out = Path(__file__).resolve().parent / "ledger_dashboard.html"
    out.write_text(html, encoding="utf-8")
    print(f"\n看板已生成: {out}")


if __name__ == "__main__":
    main()
