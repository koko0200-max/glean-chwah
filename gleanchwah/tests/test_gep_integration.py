"""GEP 集成测试 — 验证「执行 → 运行账本 → 适应度 → 进化」闭环真实可跑。

覆盖三层集成：
  1. LedgerFeedbackBridge ↔ ExecutionFitnessEvaluator（GEP 适应度内核）
     - CANCELLED 默认排除在成功率分母之外（用户叫停 ≠ 技能失败）
     - 回归门禁 critical 失败 → 一票否决（fitness=0、blocked）
     - 鲁棒性维度惩罚「同一错误反复犯」（反 reward-hacking）
  2. Orchestrator(ledger) → run_ledger → Bridge → Fitness 端到端
     - 编排器真实跑技能，账本自动记录相位，Bridge 把账本折叠成轨迹，评估器打分
     - 成功技能 success_rate=1.0；失败技能 success_rate=0.0；stopped 收敛 CANCELLED 不污染

加载策略（关键）：优先尝试真实包导入（CI/已装 dotenv 环境可用）；失败则回退到
importlib 合成包桩加载（与 _smoke2.py 一致），绕过 gleanchwah/__init__.py 的 eager
dotenv 导入，使本测试在隔离 Python 中也能独立运行。两种路径下行为完全一致。
"""

import asyncio
import importlib.util
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # glean-chwah/
PKG = ROOT / "gleanchwah"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _pkg(name: str) -> types.ModuleType:
    """合成包桩（隔离加载用）：始终新建并覆盖 sys.modules，避免复用真实包残留。"""
    m = types.ModuleType(name)
    m.__path__ = [str(PKG / name.replace(".", "/"))]
    m.__package__ = name
    sys.modules[name] = m
    return m


def _load(rel: str, modname: str):
    spec = importlib.util.spec_from_file_location(modname, PKG / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[modname] = mod
    spec.loader.exec_module(mod)
    return mod


# ── 模块解析：真实导入优先，失败回退 importlib 合成桩（绕过 eager dotenv） ────
try:
    from gleanchwah.core.orchestration import CapabilityRegistry, Orchestrator
    from gleanchwah.engine.control_signals import ControlChannel
    from gleanchwah.learning.gep.execution_fitness import (
        ExecutionFitnessEvaluator,
        ExecutionTrace,
        RegressionResult,
    )
    from gleanchwah.learning.ledger_feedback import LedgerFeedbackBridge
    from gleanchwah.sandbox.run_ledger import RunEvent, RunLedger, RunPhase
except Exception:  # 隔离环境无 dotenv：用与 _smoke2.py 同款的合成桩加载
    _pkg("gleanchwah")
    _pkg("gleanchwah.engine")
    _pkg("gleanchwah.sandbox")
    _pkg("gleanchwah.core")
    _pkg("gleanchwah.learning")
    _pkg("gleanchwah.learning.gep")
    # 先加载 orchestration 的依赖（提供相对导入所需的兄弟模块）
    _load("engine/risk_policy.py", "gleanchwah.engine.risk_policy")
    _load("engine/control_signals.py", "gleanchwah.engine.control_signals")
    _load("engine/evaluator.py", "gleanchwah.engine.evaluator")
    _ledger = _load("sandbox/run_ledger.py", "gleanchwah.sandbox.run_ledger")
    _gep = _load("learning/gep/execution_fitness.py", "gleanchwah.learning.gep.execution_fitness")
    _bridge = _load("learning/ledger_feedback.py", "gleanchwah.learning.ledger_feedback")
    # orchestration 现依赖 types.ToolCall 与 governed_executor（策略 B 治理中间件）：
    # 仅需注册进 sys.modules 供其相对导入解析，故只加载不赋值（避免遮蔽标准库 types）。
    _load("types.py", "gleanchwah.types")
    _load("core/governed_executor.py", "gleanchwah.core.governed_executor")
    _orch = _load("core/orchestration.py", "gleanchwah.core.orchestration")
    RunLedger, RunPhase, RunEvent = _ledger.RunLedger, _ledger.RunPhase, _ledger.RunEvent
    ExecutionFitnessEvaluator = _gep.ExecutionFitnessEvaluator
    ExecutionTrace = _gep.ExecutionTrace
    RegressionResult = _gep.RegressionResult
    LedgerFeedbackBridge = _bridge.LedgerFeedbackBridge
    Orchestrator, CapabilityRegistry = _orch.Orchestrator, _orch.CapabilityRegistry
    ControlChannel = sys.modules["gleanchwah.engine.control_signals"].ControlChannel


# ── 测试 1：CANCELLED 默认排除在成功率分母之外 ───────────────────────────────
def test_bridge_excludes_cancelled_from_success_rate():
    ld = RunLedger(Path(tempfile.mkdtemp()) / "t1.jsonl")
    # A 成功 / B 失败(KeyError) / C 取消(用户叫停)，均归属技能 sql_gen
    for rid, phase, err in [
        ("A", RunPhase.COMPLETED, ""),
        ("B", RunPhase.FAILED, "KeyError: 'x'"),
        ("C", RunPhase.CANCELLED, "stopped"),
    ]:
        ld.append(RunEvent(rid, RunPhase.RUNNING, payload={"task": "t"}))
        ld.append(RunEvent(rid, RunPhase.TOOL_CALLING, payload={"skill": "sql_gen"}))
        if phase == RunPhase.COMPLETED:
            ld.append(RunEvent(rid, RunPhase.COMPLETED, payload={"skill": "sql_gen"}))
        elif phase == RunPhase.FAILED:
            ld.append(RunEvent(rid, RunPhase.FAILED, payload={"skill": "sql_gen", "error": err}))
        else:
            ld.cancel(rid, reason="stopped")

    bridge = LedgerFeedbackBridge(ld)
    assert len(bridge.traces(skill_id="sql_gen")) == 2, "默认应排除 CANCELLED"
    assert len(bridge.traces(skill_id="sql_gen", include_cancelled=True)) == 3
    summ = bridge.summary()
    s = summ["sql_gen"]
    # 成功率分母排除主动取消：1 success / (3-1 effective) = 0.5
    assert s["runs"] == 3 and s["cancelled"] == 1, s
    assert s["success_rate"] == 0.5, s
    print("[OK] 1  Bridge 把 CANCELLED 排除在成功率分母外 (0.5)")


# ── 测试 2：evaluate_skill 样本量 + 小样本置信度折价 ─────────────────────────
def test_bridge_evaluate_skill_sample_size_and_confidence():
    ld = RunLedger(Path(tempfile.mkdtemp()) / "t2.jsonl")
    # 3 成功 + 1 失败（均终态，无取消），归属 report_gen
    for i, ok in enumerate([True, True, True, False]):
        rid = f"r{i}"
        phase = RunPhase.COMPLETED if ok else RunPhase.FAILED
        ld.append(RunEvent(rid, RunPhase.RUNNING, payload={"task": "t"}))
        ld.append(RunEvent(rid, RunPhase.TOOL_CALLING, payload={"skill": "report_gen"}))
        ld.append(
            RunEvent(
                rid,
                phase,
                payload={"skill": "report_gen", "error": "" if ok else "ValueError: bad"},
            )
        )
    bridge = LedgerFeedbackBridge(ld)
    fit = bridge.evaluate_skill("report_gen")
    assert fit.sample_size == 4, fit.sample_size
    assert not fit.blocked
    # 默认 min_samples=5 → 置信度 = sqrt(4/5) < 1，总分被折价（不直接给 1.0）
    assert 0.0 < fit.confidence < 1.0, fit.confidence
    assert fit.dimensions.get("success_rate") == 0.75, fit.dimensions
    print("[OK] 2  evaluate_skill 样本量=4 / 置信度折价 / success_rate=0.75")


# ── 测试 3：回归门禁 critical 失败 → 一票否决 ───────────────────────────────
def test_execution_fitness_regression_gate_blocks_on_critical():
    ev = ExecutionFitnessEvaluator()
    traces = [ExecutionTrace(skill_id="x", success=True, latency_ms=10.0) for _ in range(5)]
    # 关键回归用例失败 → 应被一票否决
    bad_reg = RegressionResult(passed=0, total=1, pass_rate=0.0, critical_failed=["core_case"])
    fit = ev.evaluate_with_traces(None, traces, bad_reg)
    assert fit.blocked is True, fit
    assert fit.total == 0.0, fit.total
    # 对照：无回归数据时不否决（按中性 0.5 计）
    fit2 = ev.evaluate_with_traces(None, traces)
    assert fit2.blocked is False and fit2.total > 0.0, fit2
    print("[OK] 3  回归门禁 critical 失败→一票否决 (blocked, total=0)")


# ── 测试 4：鲁棒性惩罚「同一错误反复犯」（反 reward-hacking） ─────────────────
def test_execution_fitness_robustness_penalizes_repeated_errors():
    ev = ExecutionFitnessEvaluator()
    same = [ExecutionTrace(skill_id="x", success=False, error_type="KeyError") for _ in range(5)]
    varied = [
        ExecutionTrace(skill_id="x", success=False, error_type=e)
        for e in ["KeyError", "ValueError", "TypeError", "IndexError", "AttributeError"]
    ]
    rob_same = ev._robustness(same)
    rob_varied = ev._robustness(varied)
    # 同一错反复犯（没真正学会）应显著低于多样边界错误
    assert rob_same < rob_varied, (rob_same, rob_varied)
    print(f"[OK] 4  鲁棒性: 同错反复={rob_same:.3f} < 多样错误={rob_varied:.3f}")


# ── 测试 5：Orchestrator(ledger) → ledger → Bridge → Fitness 端到端 ──────────
def test_orchestrator_ledger_bridge_end_to_end():
    creg = CapabilityRegistry()
    creg.register_function("ok_skill", lambda task="": f"done:{task}", description="成功技能")
    creg.register_function("boom_skill", lambda task="": 1 / 0, description="必炸技能")
    ld = RunLedger(Path(tempfile.mkdtemp()) / "t5.jsonl")
    orch = Orchestrator(creg, ledger=ld)

    for _ in range(3):
        r = asyncio.run(orch.run("跑 ok_skill"))
        assert r["ok"] and r["capability"] == "ok_skill"
    for _ in range(2):
        r = asyncio.run(orch.run("跑 boom_skill"))
        assert r["ok"] is False and "division by zero" in r["error"]  # 抛 ZeroDivisionError

    bridge = LedgerFeedbackBridge(ld)
    assert len(bridge.traces(skill_id="ok_skill")) == 3
    assert len(bridge.traces(skill_id="boom_skill")) == 2

    summ = bridge.summary()
    assert summ["ok_skill"]["success_rate"] == 1.0, summ["ok_skill"]
    assert summ["boom_skill"]["success_rate"] == 0.0, summ["boom_skill"]

    fit = bridge.evaluate_skill("ok_skill")
    assert fit.sample_size == 3 and fit.dimensions.get("success_rate") == 1.0, fit.dimensions
    print("[OK] 5  端到端: ok success_rate=1.0 / boom success_rate=0.0")


# ── 测试 6：stop 信号 → CANCELLED 不污染技能成功率 ──────────────────────────
def test_orchestrator_stop_yields_cancelled_excluded_from_fitness():
    creg = CapabilityRegistry()
    creg.register_function("slow_skill", lambda task="": f"done:{task}", description="慢技能")
    ld = RunLedger(Path(tempfile.mkdtemp()) / "t6.jsonl")
    ch = ControlChannel(run_id="stop-run")
    ch.request_stop("端到端停止")
    orch = Orchestrator(creg, ledger=ld, control=ch)
    res = asyncio.run(orch.run("跑 slow_skill"))
    assert res["ok"] is False and res["error"] == "stopped"

    rid = res["run_id"]
    assert ld.last_phase(rid) == RunPhase.CANCELLED
    bridge = LedgerFeedbackBridge(ld)
    # 停止发生在能力选择之前，运行无 skill 标签 → 不会计入 slow_skill 的轨迹
    assert bridge.traces(skill_id="slow_skill") == []
    # 但账本里它确实是 CANCELLED，汇总应记 1 次取消
    assert any(s["cancelled"] == 1 for s in bridge.summary().values())
    print("[OK] 6  stop→CANCELLED 收敛，且不污染技能成功率分母")


if __name__ == "__main__":
    import traceback

    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    passed = failed = 0
    for fn in fns:
        try:
            fn()
            passed += 1
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"[FAIL] {fn.__name__}: {e}")
            traceback.print_exc()
    print(f"\nGEP INTEGRATION TESTS: {passed} passed, {failed} failed")
    raise SystemExit(1 if failed else 0)
