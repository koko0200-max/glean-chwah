"""阶段 0 验证：UnifiedAgent 真实执行 → RunLedger → LedgerFeedbackBridge 数据管道。

策略 B（UnifiedAgent 为唯一顶层、Orchestrator 下沉为治理中间件）的「阶段 0」是把真实
Agent 运行落进规范账本，让看板/自转首次看见真实数据。本测试验证：

  1. RunLedger.record_agent_execution 把一次多技能 Agent 运行按技能拆成多条 ledger 运行；
  2. LedgerFeedbackBridge 据此按技能正确归集成功率（calc=1.0 / boom=0.0）；
  3. （尽力）UnifiedAgent._finalize 在被挂载 ledger 时确实把执行写进账本。

加载策略（关键）：优先真实包导入（CI/已装 dotenv）；失败回退 importlib 合成桩（绕过
gleanchwah/__init__ 的 eager dotenv），使隔离 Python 也能独立跑。两种路径行为一致。
"""

import importlib.util
import sys
import tempfile
import types
from datetime import datetime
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
    from gleanchwah.learning.ledger_feedback import LedgerFeedbackBridge
    from gleanchwah.sandbox.run_ledger import RunEvent, RunLedger, RunPhase
except Exception:  # 隔离环境无 dotenv：用合成桩加载
    _pkg("gleanchwah")
    _pkg("gleanchwah.engine")
    _pkg("gleanchwah.sandbox")
    _pkg("gleanchwah.core")
    _pkg("gleanchwah.learning")
    _pkg("gleanchwah.learning.gep")
    _load("types.py", "gleanchwah.types")  # 纯 stdlib，真实加载
    _ledger = _load("sandbox/run_ledger.py", "gleanchwah.sandbox.run_ledger")
    _gep = _load("learning/gep/execution_fitness.py", "gleanchwah.learning.gep.execution_fitness")
    _bridge = _load("learning/ledger_feedback.py", "gleanchwah.learning.ledger_feedback")
    RunLedger, RunPhase, RunEvent = _ledger.RunLedger, _ledger.RunPhase, _ledger.RunEvent
    LedgerFeedbackBridge = _bridge.LedgerFeedbackBridge


# ── 测试 1：record_agent_execution 把多技能运行拆成按技能归集的 ledger 运行 ──
def test_record_agent_execution_feeds_bridge():
    ld = RunLedger(Path(tempfile.mkdtemp()) / "agent.jsonl")
    # 一次 Agent 运行执行了两个技能：calc 成功、boom 失败
    tcs = [
        types.SimpleNamespace(name="calc", error=None, duration_ms=12.0),
        types.SimpleNamespace(name="boom", error="ZeroDivisionError: x", duration_ms=3.0),
    ]
    ld.record_agent_execution("run-1", "帮我算 1/0 并格式化", tcs, source="agent:default")

    bridge = LedgerFeedbackBridge(ld)
    summ = bridge.summary()
    # 应拆成两条 ledger 运行，按技能归集
    assert "calc" in summ and "boom" in summ, summ
    assert summ["calc"]["runs"] == 1 and summ["calc"]["success_rate"] == 1.0, summ["calc"]
    assert summ["boom"]["runs"] == 1 and summ["boom"]["success_rate"] == 0.0, summ["boom"]
    # run_to_trace 每条技能一条轨迹
    traces = bridge.traces()
    assert len(traces) == 2, [t.skill_id for t in traces]
    print("[OK] 阶段0 UnifiedAgent 执行 -> 账本 -> 看板按技能归集（calc=1.0 / boom=0.0）")


# ── 测试 2：（尽力）UnifiedAgent._finalize 真实落账 ─────────────────────────
def test_unified_agent_finalize_writes_ledger():
    # 尽力加载 core.agent：真实导入优先，失败则合成桩（隔离环境可能缺依赖）
    try:
        from gleanchwah.core.agent import UnifiedAgent
    except Exception as _exc:
        # 合成桩加载；skill_executor 仅提供 agent 需要的名字
        _pkg("gleanchwah.core")
        if "gleanchwah.core.skill_executor" not in sys.modules:
            se = types.ModuleType("gleanchwah.core.skill_executor")

            class SkillExecutionContext:  # noqa: N801
                def __init__(self, **kw):
                    pass

            def create_default_chain(skills_system=None):
                raise RuntimeError("stub: not used in _finalize")

            se.SkillExecutionContext = SkillExecutionContext
            se.create_default_chain = create_default_chain
            sys.modules["gleanchwah.core.skill_executor"] = se
        if "gleanchwah.types" not in sys.modules:
            _load("types.py", "gleanchwah.types")
        _agent = _load("core/agent.py", "gleanchwah.core.agent")
        UnifiedAgent = _agent.UnifiedAgent

    # 尽力获取真实 ToolCall（core.agent 已导入则 types 亦可导入；否则桩加载）
    try:
        from gleanchwah.types import ToolCall
    except Exception as _exc:
        ToolCall = _load("types.py", "gleanchwah.types").ToolCall

    # 绕过 __init__（其依赖 model_factory 等），仅装配 _finalize 所需属性
    agent = UnifiedAgent.__new__(UnifiedAgent)

    class _Cfg:
        id = "default"
        model_provider = "p"
        model = "m"
        learning_enabled = False

    agent.config = _Cfg()
    agent.memory = None
    agent.event_bus = None
    agent.learning_loop = None
    agent._thinking = None
    agent._history = []
    agent._ledger = RunLedger(Path(tempfile.mkdtemp()) / "agent2.jsonl")

    # 使用真实 ToolCall（_finalize 内部会读 .result/.error/.name 等字段）
    tcs = [ToolCall(id="t1", name="calc", arguments={}, result="2", duration_ms=5.0, error=None)]
    res = agent._finalize("算 1+1", "结果是 2", tcs, datetime.now(), 10, "trace-xyz")
    assert res.trace is not None
    summ = LedgerFeedbackBridge(agent._ledger).summary()
    assert "calc" in summ and summ["calc"]["success_rate"] == 1.0, summ
    print("[OK] UnifiedAgent._finalize 真实落账（calc success_rate=1.0）")


if __name__ == "__main__":
    test_record_agent_execution_feeds_bridge()
    test_unified_agent_finalize_writes_ledger()
    print("\nAGENT LEDGER TESTS PASSED")
