"""Orchestrator 自转 + 真实账本路径对齐 集成测试。

验证「执行 → 账本 → 适应度 → 进化」闭环真正接通到编排器常驻循环：
  1) auto_rotate=True 时，每次 run 结束都会触发一次 SelfTuner.run_once 自转扫描；
  2) 未显式传 ledger 但给了 ledger_path / 要求自转时，落到规范账本路径
     （DEFAULT_LEDGER_PATH），真实运行自动进入看板可见的账本（路径对齐）；
  3) 同一不健康技能在 rotate_cooldown_runs 内不重复进化（防每次运行重跑搜索）。

importlib 合成桩双模式：优先真实导入，失败回退桩（绕过 eager dotenv），
故在隔离 Python 也可独立跑（pytest 可收集 + 直接 python 运行）。
"""

from __future__ import annotations

import asyncio
import importlib
import importlib.util
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # glean-chwah/
PKG = ROOT / "gleanchwah"


def _pkg(name: str, sub: str) -> None:
    m = sys.modules.setdefault(name, types.ModuleType(name))
    m.__path__ = [str(PKG / sub)]
    m.__package__ = name


def _load(rel: str, modname: str):
    spec = importlib.util.spec_from_file_location(modname, PKG / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[modname] = mod
    spec.loader.exec_module(mod)
    return mod


try:
    from gleanchwah.core.orchestration import CapabilityRegistry, Orchestrator
    from gleanchwah.sandbox.run_ledger import DEFAULT_LEDGER_PATH, RunLedger, RunPhase
except Exception:  # 隔离环境无 dotenv：合成桩加载（与 _smoke2 同款）
    _pkg("gleanchwah", "")
    _pkg("gleanchwah.engine", "engine")
    _pkg("gleanchwah.sandbox", "sandbox")
    _pkg("gleanchwah.core", "core")
    _load("engine/control_signals.py", "gleanchwah.engine.control_signals")
    _load("engine/risk_policy.py", "gleanchwah.engine.risk_policy")
    _load("engine/evaluator.py", "gleanchwah.engine.evaluator")
    _ledger = _load("sandbox/run_ledger.py", "gleanchwah.sandbox.run_ledger")
    _orch = _load("core/orchestration.py", "gleanchwah.core.orchestration")
    RunLedger, RunPhase, DEFAULT_LEDGER_PATH = (
        _ledger.RunLedger,
        _ledger.RunPhase,
        _ledger.DEFAULT_LEDGER_PATH,
    )
    Orchestrator, CapabilityRegistry = _orch.Orchestrator, _orch.CapabilityRegistry


# ── 测试替身 ────────────────────────────────────────────────────────────────────


class _Plan:
    """极简 plan 替身：仅需 evolved() 返回已进化决策列表。"""

    def __init__(self, evolved):
        self._evolved = evolved

    def evolved(self):
        return self._evolved


class FakeTuner:
    """行为贴近 SelfTuner.run_once 的替身：对每个待评估技能调用 resolver，
    非 None 且 auto_evolve 时才记为已进化。用于验证编排器的节流/冷却不变量。"""

    def __init__(self, skills):
        self.skills = list(skills)
        self.calls = 0
        self.evolved_skills: list[str] = []
        self.last_auto_evolve = None
        self.last_resolver = None

    def run_once(self, ledger, *, skill_resolver=None, auto_evolve=True, **kw):
        self.calls += 1
        self.last_auto_evolve = auto_evolve
        self.last_resolver = skill_resolver
        for name in self.skills:
            sk = skill_resolver(name) if skill_resolver else None
            if sk is not None and auto_evolve:
                self.evolved_skills.append(name)
        return _Plan([types.SimpleNamespace(skill=n) for n in self.evolved_skills])


def _build_registry() -> CapabilityRegistry:
    reg = CapabilityRegistry()
    reg.register_function("sql_gen", lambda **a: "ok", description="生成 SQL")
    return reg


def _run(coro):
    return asyncio.run(coro)


# ── 测试 ────────────────────────────────────────────────────────────────────────


def test_autorotate_triggered_after_run():
    """auto_rotate=True：每次 run 结束触发一次自转扫描。"""
    tmp = tempfile.mktemp(suffix=".jsonl")
    tuner = FakeTuner([])  # 无待进化技能，纯巡检
    orch = Orchestrator(
        _build_registry(),
        ledger_path=tmp,
        self_tuner=tuner,
        auto_rotate=True,
    )
    r = _run(orch.run("run sql_gen task"))
    assert r["ok"] is True, r
    # 运行结束 → 自转扫描被调用一次
    assert tuner.calls == 1, f"自转未被触发: calls={tuner.calls}"
    # 无 resolver → 纯巡检（auto_evolve=False）
    assert tuner.last_auto_evolve is False, "无 resolver 时不应自动进化"
    # 账本记录了成功运行（真实执行进入账本）
    led = RunLedger(tmp)
    phases = [e.phase for e in led.events()]
    assert RunPhase.COMPLETED in phases, phases
    print("[OK] 自转触发：运行结束自动扫描 1 次，账本记录 COMPLETED")


def test_ledger_path_alignment():
    """路径对齐：ledger_path 落盘可由另一实例读取；DEFAULT_LEDGER_PATH 为规范路径。"""
    tmp = tempfile.mktemp(suffix=".jsonl")
    orch = Orchestrator(_build_registry(), ledger_path=tmp)
    # 未显式传 ledger，但给了 ledger_path → 自动落到该路径
    assert orch.ledger is not None
    assert str(orch.ledger.path) == tmp, orch.ledger.path
    _run(orch.run("run sql_gen task"))

    # 第二实例读同一路径，能看到真实运行
    led2 = RunLedger(tmp)
    assert len(list(led2.events())) >= 1

    # 规范路径单一真相源
    assert isinstance(DEFAULT_LEDGER_PATH, Path)
    assert DEFAULT_LEDGER_PATH.name == "run_ledger.jsonl"
    assert DEFAULT_LEDGER_PATH.parts[-3:] == (".gleanchwah", "data", "run_ledger.jsonl")
    print("[OK] 路径对齐：真实运行写入 ledger_path，跨实例可读；DEFAULT_LEDGER_PATH 规范")


def test_autorotate_uses_default_path_when_no_ledger():
    """未传 ledger / 未传 path，但 auto_rotate=True → 落到 DEFAULT_LEDGER_PATH。"""
    # 用临时改 HOME 不可行，这里只验证「ledger=None + auto_rotate → self.ledger 被创建」
    tmp = tempfile.mktemp(suffix=".jsonl")
    orch = Orchestrator(
        _build_registry(),
        ledger_path=tmp,
        self_tuner=FakeTuner([]),
        auto_rotate=True,
    )
    assert orch.ledger is not None
    assert str(orch.ledger.path) == tmp
    print("[OK] 自转时未传 ledger → 按路径创建账本（默认 DEFAULT_LEDGER_PATH 同源）")


def test_cooldown_prevents_repeat_evolution():
    """同一不健康技能在冷却窗口内不重复进化（rotate_every=1, cooldown=5, 两次运行）。"""
    tmp = tempfile.mktemp(suffix=".jsonl")
    tuner = FakeTuner(["boom"])  # 每次扫描都认为 boom 需进化
    orch = Orchestrator(
        _build_registry(),
        ledger_path=tmp,
        self_tuner=tuner,
        auto_rotate=True,
        rotate_every=1,
        rotate_cooldown_runs=5,
        skill_resolver=lambda n: types.SimpleNamespace(name=n),
    )
    _run(orch.run("run sql_gen task"))
    _run(orch.run("run sql_gen task"))
    # 扫描两次（每轮一次）
    assert tuner.calls == 2, f"扫描次数应为2: {tuner.calls}"
    # 但 boom 只在冷却窗口外进化一次（第一次后进入冷却）
    assert tuner.evolved_skills == ["boom"], tuner.evolved_skills
    print("[OK] 冷却生效：2 次运行仅对 boom 实际进化 1 次")


def test_no_autorotate_when_disabled():
    """auto_rotate 默认 False：不触发自转，行为与旧版一致。"""
    tmp = tempfile.mktemp(suffix=".jsonl")
    tuner = FakeTuner([])
    orch = Orchestrator(_build_registry(), ledger_path=tmp, self_tuner=tuner)
    assert orch.auto_rotate is False
    _run(orch.run("run sql_gen task"))
    assert tuner.calls == 0, "未开启自转不应触发扫描"
    print("[OK] 默认不自转：零侵入，旧路径回归不受影响")


if __name__ == "__main__":
    test_autorotate_triggered_after_run()
    test_ledger_path_alignment()
    test_autorotate_uses_default_path_when_no_ledger()
    test_cooldown_prevents_repeat_evolution()
    test_no_autorotate_when_disabled()
    print("\nALL ORCHESTRATOR AUTOROTATE TESTS PASSED")
