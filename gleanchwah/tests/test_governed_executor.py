"""GovernedExecutor 治理中间件 + BLOCKED 不污染成功率分母 的集成验证。

策略 B（UnifiedAgent 唯一顶层、Orchestrator 下沉为治理中间件）下，治理能力从
Orchestrator.run() 抽成可复用 GovernedExecutor。本测试验证：

  1. policy DENY → 拦截，底层 exec_fn 不被调用；
  2. policy ASK + approval=False → 拦截（approval_denied）；
  3. policy ASK + approval=True → 放行执行；
  4. control 停止（默认 raise_on_stop=False）→ 降级为 governance:stopped: 拦截态；
  5. control 停止 + raise_on_stop=True → 抛 StopRequested（Orchestrator 语义）；
  6. 无治理组件 → 直接执行；
  7. 端到端：GovernedExecutor 拦截 → RunLedger 记 BLOCKED → LedgerFeedbackBridge 排除分母
     （成功率 = 成功/有效，有效 = runs - cancelled - blocked）。

加载策略：真实导入优先；失败回退 importlib 合成桩（绕过 eager dotenv），隔离 Python 可跑。
"""

import asyncio
import importlib.util
import sys
import tempfile
import types
from enum import StrEnum
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # glean-chwah/
PKG = ROOT / "gleanchwah"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _pkg(name: str) -> types.ModuleType:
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


try:
    from gleanchwah.core.governed_executor import GovernedExecutor
    from gleanchwah.engine.control_signals import ControlChannel, StopRequested
    from gleanchwah.engine.risk_policy import RiskDecision, RiskLevel
    from gleanchwah.learning.ledger_feedback import LedgerFeedbackBridge
    from gleanchwah.sandbox.run_ledger import GOVERNANCE_ERROR_PREFIX, RunLedger, RunPhase
    from gleanchwah.types import ToolCall
except Exception:  # 隔离环境无 dotenv：合成桩 + 真实文件加载
    _pkg("gleanchwah")
    _pkg("gleanchwah.engine")
    _pkg("gleanchwah.core")
    _pkg("gleanchwah.sandbox")
    _pkg("gleanchwah.learning")
    _pkg("gleanchwah.learning.gep")

    _rp = types.ModuleType("gleanchwah.engine.risk_policy")
    from dataclasses import dataclass, field

    class RiskLevel(StrEnum):
        ALLOW = "allow"
        ASK = "ask"
        REVIEW = "review"
        DENY = "deny"

    @dataclass
    class RiskDecision:
        level: RiskLevel
        target: str = ""
        reasons: list = field(default_factory=list)
        matched_rules: list = field(default_factory=list)

        @property
        def requires_approval(self) -> bool:
            return self.level in (RiskLevel.ASK, RiskLevel.REVIEW)

        def explain(self):
            return "; ".join(self.reasons) or str(self.level)

    _rp.RiskLevel = RiskLevel
    _rp.RiskDecision = RiskDecision
    _rp.RiskPolicy = object
    sys.modules["gleanchwah.engine.risk_policy"] = _rp

    _cs = types.ModuleType("gleanchwah.engine.control_signals")

    class StopRequested(Exception):
        def __init__(self, reason=""):
            self.reason = reason

    class ControlChannel:
        def __init__(self, stopped: bool = False):
            self._stopped = stopped

        async def acheckpoint(self, run_id: str = ""):
            if self._stopped:
                raise StopRequested("stopped")

    _cs.StopRequested = StopRequested
    _cs.ControlChannel = ControlChannel
    sys.modules["gleanchwah.engine.control_signals"] = _cs

    _load("types.py", "gleanchwah.types")
    _ledger_mod = _load("sandbox/run_ledger.py", "gleanchwah.sandbox.run_ledger")
    _load("learning/gep/execution_fitness.py", "gleanchwah.learning.gep.execution_fitness")
    _bridge_mod = _load("learning/ledger_feedback.py", "gleanchwah.learning.ledger_feedback")
    _gov_mod = _load("core/governed_executor.py", "gleanchwah.core.governed_executor")
    RunLedger = _ledger_mod.RunLedger
    RunPhase = _ledger_mod.RunPhase
    GOVERNANCE_ERROR_PREFIX = _ledger_mod.GOVERNANCE_ERROR_PREFIX
    LedgerFeedbackBridge = _bridge_mod.LedgerFeedbackBridge
    GovernedExecutor = _gov_mod.GovernedExecutor
    ToolCall = sys.modules["gleanchwah.types"].ToolCall


# ── 测试辅助 ──────────────────────────────────────────────────────────────────
def _fake_policy(level, requires_approval: bool = False):
    class _P:
        def __init__(self):
            self._lvl = level
            self._req = requires_approval

        def evaluate(self, action):
            return RiskDecision(level=self._lvl, target=action, reasons=["blocked by test"])

    return _P()


class _FakeControl:
    def __init__(self, stopped: bool = False):
        self._stopped = stopped

    async def acheckpoint(self, run_id: str = ""):
        if self._stopped:
            raise StopRequested("stopped")


def _make_exec(calls: dict):
    async def _fn() -> ToolCall:
        calls["n"] += 1
        return ToolCall(id="t1", name="calc", arguments={}, result="2", duration_ms=5.0)

    return _fn


# ── 测试 1-6：GovernedExecutor 治理逻辑 ───────────────────────────────────────
def test_policy_deny_blocks_and_skips_execution():
    calls = {"n": 0}
    gov = GovernedExecutor(policy=_fake_policy(RiskLevel.DENY))
    tc = asyncio.run(gov.execute("calc", _make_exec(calls)))
    assert tc.error.startswith(GOVERNANCE_ERROR_PREFIX + "policy_denied:"), tc.error
    assert calls["n"] == 0, "底层执行不应被调用"
    print("[OK] policy DENY → 拦截且不执行底层")


def test_approval_denied_blocks():
    calls = {"n": 0}
    gov = GovernedExecutor(
        policy=_fake_policy(RiskLevel.ASK, requires_approval=True),
        approval_fn=lambda d: False,
    )
    tc = asyncio.run(gov.execute("calc", _make_exec(calls)))
    assert tc.error.startswith(GOVERNANCE_ERROR_PREFIX + "approval_denied:"), tc.error
    assert calls["n"] == 0
    print("[OK] policy ASK + approval=False → approval_denied 拦截")


def test_approval_granted_executes():
    calls = {"n": 0}
    gov = GovernedExecutor(
        policy=_fake_policy(RiskLevel.ASK, requires_approval=True),
        approval_fn=lambda d: True,
    )
    tc = asyncio.run(gov.execute("calc", _make_exec(calls)))
    assert tc.error is None and calls["n"] == 1, tc
    print("[OK] policy ASK + approval=True → 放行执行")


def test_control_stopped_downgrades_to_blocked():
    calls = {"n": 0}
    gov = GovernedExecutor(control=_FakeControl(stopped=True))
    tc = asyncio.run(gov.execute("calc", _make_exec(calls)))
    assert tc.error.startswith(GOVERNANCE_ERROR_PREFIX + "stopped:"), tc.error
    assert calls["n"] == 0
    print("[OK] control 停止（默认降级）→ governance:stopped: 拦截态（不抛异常）")


def test_control_stopped_raises_when_requested():
    gov = GovernedExecutor(control=_FakeControl(stopped=True), raise_on_stop=True)
    try:
        asyncio.run(gov.execute("calc", _make_exec({"n": 0})))
        raise AssertionError("应当抛 StopRequested")
    except StopRequested:
        pass
    print("[OK] control 停止 + raise_on_stop=True → 抛 StopRequested（Orchestrator 语义）")


def test_no_governance_executes_directly():
    calls = {"n": 0}
    gov = GovernedExecutor()
    tc = asyncio.run(gov.execute("calc", _make_exec(calls)))
    assert tc.error is None and calls["n"] == 1, tc
    print("[OK] 无治理组件 → 直接执行（零侵入）")


# ── 测试 7：端到端 拦截 → BLOCKED → 不污染成功率分母 ──────────────────────────
def test_governance_block_excluded_from_success_rate():
    gov = GovernedExecutor(policy=_fake_policy(RiskLevel.DENY))
    tc_blocked = asyncio.run(
        gov.execute("boom", _make_exec({"n": 0}))
    )  # governance:policy_denied:...
    tc_ok = ToolCall(id="t2", name="calc", arguments={}, result="2", duration_ms=5.0)

    led = RunLedger(Path(tempfile.mkdtemp()) / "g.jsonl")
    led.record_agent_execution("run-y", "q", [tc_ok, tc_blocked], source="t")
    summ = LedgerFeedbackBridge(led).summary()

    # boom 被治理拦截 → 记 BLOCKED，不计入成功率分母
    assert summ["boom"]["blocked"] == 1, summ["boom"]
    # calc 成功率 = 1/1 = 1.0（boom 的拦截不拉低 calc）
    assert summ["calc"]["success_rate"] == 1.0, summ["calc"]
    # 整体：runs=2, blocked=1, effective=1, success=1 → 1.0
    assert summ["calc"]["runs"] == 1 and summ["boom"]["runs"] == 1
    print("[OK] 端到端：治理拦截→BLOCKED→成功率分母排除（calc=1.0 / boom 不污染）")


if __name__ == "__main__":
    test_policy_deny_blocks_and_skips_execution()
    test_approval_denied_blocks()
    test_approval_granted_executes()
    test_control_stopped_downgrades_to_blocked()
    test_control_stopped_raises_when_requested()
    test_no_governance_executes_directly()
    test_governance_block_excluded_from_success_rate()
    print("\nGOVERNED EXECUTOR TESTS PASSED")
