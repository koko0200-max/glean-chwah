"""SelfTuner 自转 + 账本学习看板 集成测试。

覆盖「执行 → 账本 → 适应度 → 进化」常驻闭环：
1. run_once 触发逻辑：健康技能跳过、不健康技能进化、CANCELLED 不污染分母；
2. use_engine 把基因搜索委托给 EvolutionEngine（P0 双进化器分叉归并验证）；
3. 账本学习看板 render 正确产出 HTML。

双模式：pytest 可收集；隔离 Python 下 `python test_self_tuner_rotation.py` 独立可跑
（importlib 合成桩绕过 eager dotenv）。
"""

from __future__ import annotations

import importlib
import importlib.util
import sys
import types
from pathlib import Path

# ── 导入自举：真实导入优先，失败回退合成桩 ────────────────────────────────────
ROOT = Path(__file__).resolve().parents[2]  # glean-chwah/
PKG = ROOT / "gleanchwah"

try:
    from gleanchwah.learning.ledger_dashboard import render  # noqa: F401
    from gleanchwah.learning.ledger_feedback import LedgerFeedbackBridge  # noqa: F401
    from gleanchwah.learning.self_tuner import (  # noqa: F401
        EvolutionReport,
        RotationPlan,
        SelfTuner,
    )
    from gleanchwah.sandbox.run_ledger import RunEvent, RunLedger, RunPhase  # noqa: F401

    _STUB = False
except Exception as _exc:
    _STUB = True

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

    _pkg("gleanchwah", "")
    _pkg("gleanchwah.sandbox", "sandbox")
    _pkg("gleanchwah.learning", "learning")
    _pkg("gleanchwah.learning.gep", "learning/gep")

    _load("sandbox/run_ledger.py", "gleanchwah.sandbox.run_ledger")
    for f in [
        "learning/gep/capsule_builder.py",
        "learning/gep/gene_decomposer.py",
        "learning/gep/gene_registry.py",
        "learning/gep/mutation_engine.py",
        "learning/gep/selection_engine.py",
        "learning/gep/fitness_evaluator.py",
        "learning/gep/evolution_audit.py",
        "learning/gep/evolution_engine.py",
        "learning/gep/execution_fitness.py",
        "learning/ledger_feedback.py",
        "learning/real_metrics.py",
    ]:
        _load(f, "gleanchwah." + f.replace("/", ".").replace(".py", ""))
    _load("learning/self_tuner.py", "gleanchwah.learning.self_tuner")
    _load("learning/ledger_dashboard.py", "gleanchwah.learning.ledger_dashboard")

    from gleanchwah.learning.ledger_dashboard import render
    from gleanchwah.learning.ledger_feedback import LedgerFeedbackBridge
    from gleanchwah.learning.self_tuner import EvolutionReport, SelfTuner
    from gleanchwah.sandbox.run_ledger import RunEvent, RunLedger, RunPhase

import tempfile  # noqa: E402

# ── 合成账本 ─────────────────────────────────────────────────────────────────


def _add_run(ledger: RunLedger, rid: str, skill: str, terminal: RunPhase, error: str = "") -> None:
    base = 1000.0 + (hash(rid) % 1000)
    ledger.append(RunEvent(rid, RunPhase.RUNNING, ts=base, payload={"skill": skill}))
    ledger.append(RunEvent(rid, RunPhase.TOOL_CALLING, ts=base + 0.05, payload={"skill": skill}))
    if terminal == RunPhase.COMPLETED:
        ledger.append(RunEvent(rid, RunPhase.COMPLETED, ts=base + 0.1, payload={"skill": skill}))
    elif terminal == RunPhase.FAILED:
        ledger.append(
            RunEvent(rid, RunPhase.FAILED, ts=base + 0.1, payload={"skill": skill, "error": error})
        )
    else:  # CANCELLED
        ledger.append(RunEvent(rid, RunPhase.CANCELLED, ts=base + 0.1, payload={"skill": skill}))


def make_ledger() -> RunLedger:
    """sql_gen(健康) / boom_skill(失败) / mixed_skill(成功+CANCELLED 混合)。"""
    tf = tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False)  # noqa: SIM115
    tf.close()
    ledger = RunLedger(tf.name)
    for i in range(4):
        _add_run(ledger, f"ok-{i}", "sql_gen", RunPhase.COMPLETED)
    for i in range(4):
        _add_run(ledger, f"boom-{i}", "boom_skill", RunPhase.FAILED, error="KeyError: 'x'")
    # 3 条：1 成功 + 2 主动取消 —— 验证 CANCELLED 排除后成功率=1.0 而非 1/3
    _add_run(ledger, "mix-0", "mixed_skill", RunPhase.COMPLETED)
    _add_run(ledger, "mix-1", "mixed_skill", RunPhase.CANCELLED)
    _add_run(ledger, "mix-2", "mixed_skill", RunPhase.CANCELLED)
    return ledger


# ── 测试 ─────────────────────────────────────────────────────────────────────


def test_run_once_trigger_logic():
    ledger = make_ledger()
    tuner = SelfTuner()  # 默认 use_engine=False，纯巡检
    plan = tuner.run_once(
        ledger, skill_resolver=None, min_runs=3, fitness_floor=0.6, success_floor=0.7
    )
    dec = {d.skill: d for d in plan}
    # 健康技能跳过
    assert dec["sql_gen"].action == "skip", dec["sql_gen"].reason
    # 失败技能触发进化
    assert dec["boom_skill"].action == "evolve", dec["boom_skill"].reason
    # 混合技能：CANCELLED 排除后成功率=1.0（核心不变式）；但真实样本仅 1 → 置信度折价
    # 使总适应度偏低而被标记进化（理由应为「总适应度」而非「成功率」，证明分母未被污染）
    bridge = LedgerFeedbackBridge(ledger)
    assert bridge.summary()["mixed_skill"]["success_rate"] == 1.0
    assert "成功率" not in dec["mixed_skill"].reason, dec["mixed_skill"].reason
    print("[OK] run_once 触发逻辑：健康跳过 / 失败进化 / CANCELLED 排除分母(成功率=1.0)")


def test_run_once_baseline_passthrough():
    ledger = make_ledger()
    captured = []

    def fake_evolve(skill, **kw):
        captured.append((skill.name, kw))
        return EvolutionReport(skill_name=skill.name, initial_genes=0)

    tuner = SelfTuner()
    tuner.evolve = fake_evolve  # 拦截真实进化，只记录基线

    def resolver(name):
        return types.SimpleNamespace(name=name)

    tuner.run_once(
        ledger, skill_resolver=resolver, min_runs=3, fitness_floor=0.6, success_floor=0.7
    )
    names = {c[0] for c in captured}
    # sql_gen(健康)跳过；boom_skill(失败)与 mixed_skill(仅1样本,置信度折价)触发
    assert names == {"boom_skill", "mixed_skill"}, names
    by_name = dict(captured)
    # 进化收到的基线 = 账本真实指标（boom 全失败 → success_rate=0）
    assert by_name["boom_skill"]["success_rate"] == 0.0, by_name["boom_skill"]
    assert by_name["boom_skill"]["use_real_metrics"] is False
    print("[OK] run_once 基线透传：仅不健康技能进化，基线=真实成功率(boom=0.0)")


def test_use_engine_delegates_to_evolution_engine():
    make_ledger()
    import gleanchwah.learning.gep.evolution_engine  # noqa: F401

    evo_mod = sys.modules["gleanchwah.learning.gep.evolution_engine"]

    captured = {}

    def fake_evolve(self, seed_capsule, fitness_fn, lineage_id=""):
        captured["called"] = True
        captured["seed"] = seed_capsule
        # 验证 fitness_fn 可被调用（真实指标基线注入）
        _ = fitness_fn(seed_capsule)
        fake_capsule = types.SimpleNamespace(
            skill_name="boom_skill",
            capsule_id="engine-best",
            generation=1,
            genes=[types.SimpleNamespace(gene_id="g", version="1", lineage_id="L", kind="param")],
            description="",
            instructions="",
        )
        return types.SimpleNamespace(
            best_capsule=fake_capsule,
            best_fitness=0.91,
            generations_run=5,
            converged=True,
            archive=[],
            history=[],
            audit=None,
        )

    evo_mod.EvolutionEngine.evolve = fake_evolve

    class _FakeGene:
        lineage_id = "L"
        gene_id = "g1"
        version = "1"
        kind = "param"

    class _FakeCapsule:
        def __init__(self, name):
            self.name = name
            self.skill_name = name
            self.capsule_id = "cap-0"
            self.generation = 0
            self.genes = [_FakeGene()]
            self.description = ""
            self.instructions = ""

        def to_skill(self):
            return types.SimpleNamespace(name=self.skill_name)

    tuner = SelfTuner(use_engine=True)
    tuner._decomposer.decompose = lambda skill: [_FakeGene()]
    tuner._builder.build = lambda name, genes, generation=0: _FakeCapsule(name)
    tuner._registry.register = lambda *a, **k: None  # 不落库/不校验基因字段
    tuner._audit.record_mutation = lambda *a, **k: None  # 不落库

    rep = tuner.evolve(_FakeCapsule("boom_skill"), use_real_metrics=False, use_engine=True)
    assert captured.get("called") is True, "EvolutionEngine.evolve 未被调用"
    # 引擎结果（fake_capsule）被采纳为最终父代，final_fitness 为对其重算的真实适应度
    assert rep.steps and rep.steps[0].strategy == "engine_population"
    assert 0.0 <= rep.final_fitness <= 1.0, rep.final_fitness
    print("[OK] use_engine 委托 EvolutionEngine：人口搜索接管基因搜索（P0 分叉归并）")


def test_dashboard_render():
    ledger = make_ledger()
    html = render(ledger)
    assert "sql_gen" in html and "boom_skill" in html
    assert "整体成功率" in html
    assert True
    print("[OK] 账本学习看板 render：HTML 正确包含各技能与整体统计")


def test_dashboard_main_cli():
    ledger = make_ledger()
    out = tempfile.NamedTemporaryFile(suffix=".html", delete=False)  # noqa: SIM115
    out.close()
    from gleanchwah.learning.ledger_dashboard import main

    rc = main(["--ledger", str(Path(ledger.path)), "--out", out.name])
    assert rc == 0
    content = Path(out.name).read_text(encoding="utf-8")
    assert "sql_gen" in content
    print("[OK] 账本学习看板 main()：CLI 落盘 HTML 成功")


def _run_all():
    test_run_once_trigger_logic()
    test_run_once_baseline_passthrough()
    test_use_engine_delegates_to_evolution_engine()
    test_dashboard_render()
    test_dashboard_main_cli()
    print("\nALL SELF-TUNER ROTATION TESTS PASSED")


if __name__ == "__main__":
    _run_all()
