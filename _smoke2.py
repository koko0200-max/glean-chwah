"""Standalone logic smoke test — bypasses gleanchwah/__init__.py (which eagerly
imports dotenv etc., absent in the isolated test Python) by loading each new
module through importlib with synthetic package stubs. No real subprocess is
spawned (GuardedSandbox is only exercised on its READONLY blocking path)."""
import asyncio
import importlib.util
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PKG = ROOT / "gleanchwah"


def _pkg(name: str) -> types.ModuleType:
    m = types.ModuleType(name)
    m.__path__ = [str(PKG / name.replace(".", "/"))]
    m.__package__ = name
    sys.modules[name] = m
    return m


# 预置空包桩，避免触发真实 __init__.py（它会 import dotenv 等未装依赖）
_g = _pkg("gleanchwah")
_g.engine = _pkg("gleanchwah.engine")
_g.sandbox = _pkg("gleanchwah.sandbox")
_g.core = _pkg("gleanchwah.core")


def _load(relpath: str, modname: str):
    spec = importlib.util.spec_from_file_location(modname, PKG / relpath)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[modname] = mod
    spec.loader.exec_module(mod)
    return mod


risk = _load("engine/risk_policy.py", "gleanchwah.engine.risk_policy")
ledger = _load("sandbox/run_ledger.py", "gleanchwah.sandbox.run_ledger")
session = _load("sandbox/session.py", "gleanchwah.sandbox.session")
skill = _load("core/skill_registry.py", "gleanchwah.core.skill_registry")
guarded = _load("sandbox/guarded_sandbox.py", "gleanchwah.sandbox.guarded_sandbox")
control = _load("engine/control_signals.py", "gleanchwah.engine.control_signals")
evaluator = _load("engine/evaluator.py", "gleanchwah.engine.evaluator")
handoff = _load("engine/handoff.py", "gleanchwah.engine.handoff")
# 注意：局部名不能叫 types，否则遮蔽顶部 `import types`，令后续 _pkg() 里的
# types.ModuleType 解析到 gleanchwah.types（无 ModuleType 属性）而报错。
# sys.modules["gleanchwah.types"] 已由 _load 内部注册，orchestration 仍可正常导入。
types_mod = _load("types.py", "gleanchwah.types")
governed = _load("core/governed_executor.py", "gleanchwah.core.governed_executor")
orch = _load("core/orchestration.py", "gleanchwah.core.orchestration")

# learning 包桩：ledger_feedback 依赖 execution_fitness（均为纯标准库，无外部依赖）
_g.learning = _pkg("gleanchwah.learning")
_g.learning.gep = _pkg("gleanchwah.learning.gep")
gep_fit = _load("learning/gep/execution_fitness.py", "gleanchwah.learning.gep.execution_fitness")
ledger_fb = _load("learning/ledger_feedback.py", "gleanchwah.learning.ledger_feedback")

# 1) risk_policy
p = risk.RiskPolicy.default()
assert p.evaluate("rm -rf /data").level == risk.RiskLevel.DENY
assert p.evaluate("requests.get('http://x')").level == risk.RiskLevel.ASK
assert p.evaluate("print(1)").level == risk.RiskLevel.ALLOW
print("[OK] risk_policy — DENY/ASK/ALLOW 分级正确")

# 2) run_ledger
RunLedger, RunPhase = ledger.RunLedger, ledger.RunPhase
ld = RunLedger(Path(tempfile.mkdtemp()) / "runs.jsonl")
with ld.session("r1", meta={"x": 1}) as run:
    run.record(RunPhase.TOOL_CALLING, code="x")
    run.complete()
assert ld.last_phase("r1") == RunPhase.COMPLETED
# 模拟「进程崩溃、未正常退出 with 上下文」：直接追加非终态事件
ld.append(ledger.RunEvent("r2", RunPhase.RUNNING))
rec = ld.recover()
assert "r2" in rec and ld.last_phase("r2") == RunPhase.FAILED
print("[OK] run_ledger — 完成记录 + 非终态收敛为 FAILED 正确")

# 3) skill_registry
SkillRegistry = skill.SkillRegistry
reg = SkillRegistry.scan([ROOT / "community" / "skills"])
pm = [e for e in reg.entries if e.name == "ppt-master"][0]
assert pm.capabilities, "capabilities empty"
assert pm.description.startswith("AI-driven"), pm.description
hits = reg.recommend("生成 PPTX")
assert hits and hits[0].name == "ppt-master"
print("[OK] skill_registry — 扫描/解析/推荐正确, ppt-master 描述与能力已解析:", [e.name for e in hits])

# 4) orchestration
CapabilityRegistry, Orchestrator = orch.CapabilityRegistry, orch.Orchestrator
creg = CapabilityRegistry()
creg.register_function("echo", lambda task="": f"got:{task}", description="回显任务")
o = Orchestrator(creg)
res = asyncio.run(o.run("回显一下这个任务"))
assert res["ok"] and res["capability"] == "echo", res
print("[OK] orchestration — 关键词路由 + 能力执行正确:", res["result"])

# 5) guarded_sandbox (READONLY 路径，不起子进程)
GuardedSandbox, SandboxMode = guarded.GuardedSandbox, guarded.SandboxMode
sbx = GuardedSandbox.default()
assert sbx.mode == SandboxMode.READONLY
r = asyncio.run(sbx.run("print(1)"))
assert r.success is False and r.blocked_reasons, r
print("[OK] guarded_sandbox — 默认只读, 执行被阻断(无副作用)")

# 6) control_signals — 协作式中断
ControlChannel, ControlState, StopRequested = (
    control.ControlChannel, control.ControlState, control.StopRequested)
ch = ControlChannel(run_id="c1")
assert ch.state() == ControlState.RUNNING
ch.request_stop("用户点停止")
assert ch.is_stopped()
try:
    ch.checkpoint()
    raise AssertionError("checkpoint 未在 STOPPED 抛出")
except StopRequested as s:
    assert s.reason == "用户点停止"
# pause -> resume（用后台线程 resume，验证阻塞检查点能被唤醒）
import threading as _th
ch2 = ControlChannel(run_id="c2", poll_interval=0.01)
ch2.request_pause("暂停")
assert ch2.is_paused()
_th.Timer(0.05, ch2.resume).start()
ch2.checkpoint()  # 阻塞至 resume 后返回
assert ch2.state() == ControlState.RUNNING
# 文件通道：外部写文件即可叫停
import tempfile as _tf
ctl_path = Path(_tf.mkdtemp()) / "r.ctl"
ch3 = ControlChannel(run_id="c3", path=ctl_path)
ctl_path.write_text('{"state":"stopped","reason":"外部进程"}', encoding="utf-8")
assert ch3.is_stopped(), "文件通道未生效"
print("[OK] control_signals — stop/pause/resume + 文件通道 全部生效")

# 7) evaluator — 自检重试（Evaluator-Optimizer）
HeuristicEvaluator, optimize = evaluator.HeuristicEvaluator, evaluator.optimize
ev = HeuristicEvaluator(min_len=5, must_include=["结论"], threshold=0.99)
assert ev.evaluate("t", "太短").passed is False
assert ev.evaluate("t", "这里有明确结论内容").passed is True
# 生产函数：第一次给残次品，收到反馈后补上「结论」→ 应收敛
_state = {"n": 0}
def _produce(task, feedback=None):
    _state["n"] += 1
    return "初稿内容不足" if feedback is None else "改进后的完整结论内容"
opt = asyncio.run(optimize("写摘要", _produce, ev, max_rounds=3, threshold=0.99))
assert opt.converged and "结论" in str(opt.best_output), opt
assert opt.rounds == 2, opt.rounds  # 第1轮不达标 -> 带反馈第2轮达标
print("[OK] evaluator — 打分 + 带反馈重试收敛正确, rounds=", opt.rounds)

# 8) handoff — 交还控制权协议
HandoffBroker, from_risk_decision = handoff.HandoffBroker, handoff.from_risk_decision
dec = p.evaluate("sudo rm x")  # REVIEW 级
req = from_risk_decision(dec, run_id="h1")
assert req.level >= risk.RiskLevel.ASK and req.options
broker = HandoffBroker(default_timeout=1.0)
broker.submit(req)
assert len(broker.pending()) == 1
_th.Timer(0.05, lambda: broker.resolve(req.id, approved=True, responder="刘老师")).start()
resp = broker.wait(req.id, timeout=1.0)
assert resp.approved is True and resp.responder == "刘老师", resp
# 超时保守拒绝
req2 = from_risk_decision(dec)
broker.submit(req2)
assert broker.wait(req2.id, timeout=0.05).approved is False
print("[OK] handoff — 风险->请求->等待->答复 + 超时保守拒绝 正确")

# 9) parallelization — CapabilityRegistry.execute_many
creg2 = CapabilityRegistry()
creg2.register_function("double", lambda task="": int(task) * 2, description="翻倍")
creg2.register_function("boom", lambda task="": 1 / 0, description="会炸")
batch = asyncio.run(creg2.execute_many(
    [("double", {"task": "3"}), ("boom", {"task": "0"}), ("double", {"task": "10"})],
    max_concurrency=3))
assert batch[0]["result"] == 6 and batch[2]["result"] == 20
assert batch[1]["ok"] is False and "error" in batch[1]  # 单点失败被隔离
print("[OK] parallelization — 并发批量执行 + 子任务失败隔离 正确")

# 10) orchestration 集成：中断 / 自检 / 交还 接入主循环
creg3 = CapabilityRegistry()
creg3.register_function("writer", lambda task="": f"{task} 的结论", description="写作 结论")
# 10a) 中断：run 前置 STOPPED -> 受控退出
ch_stop = ControlChannel(run_id="o1")
ch_stop.request_stop("集成测试停止")
o_stop = Orchestrator(creg3, control=ch_stop)
res_stop = asyncio.run(o_stop.run("写点东西"))
assert res_stop["ok"] is False and res_stop["error"] == "stopped", res_stop
# 10b) 自检：evaluator 挂载后结果带 eval 信息
o_eval = Orchestrator(creg3, evaluator=HeuristicEvaluator(must_include=["结论"], threshold=0.99),
                      eval_threshold=0.99, max_eval_rounds=2)
res_eval = asyncio.run(o_eval.run("写点东西 结论"))
assert res_eval["ok"] and "eval" in res_eval and res_eval["eval"]["score"] >= 0.0, res_eval
print("[OK] orchestration 集成 — 中断受控退出 + 自检信息回传 正确, eval=", res_eval["eval"])

# 11) run_ledger — 停止意图收敛为 CANCELLED（避免污染失败率统计）
RunEvent = ledger.RunEvent  # 便捷别名
ldc = RunLedger(Path(tempfile.mkdtemp()) / "cancel.jsonl")
ldc.append(RunEvent("c-r1", RunPhase.RUNNING))           # 模拟运行中途
ldc.request_cancel("c-r1", reason="用户主动叫停")          # 账本侧留痕
rec_c = ldc.recover()
assert "c-r1" in rec_c and ldc.last_phase("c-r1") == RunPhase.CANCELLED, ldc.last_phase("c-r1")
# cancel 幂等：已是终态不再重复收敛
assert ldc.cancel("c-r1") is False
# 未留停止意图的非终态运行仍收敛为 FAILED（对照）
ldc.append(RunEvent("c-r2", RunPhase.TOOL_CALLING))
rec_c2 = ldc.recover()
assert "c-r2" in rec_c2 and ldc.last_phase("c-r2") == RunPhase.FAILED
print("[OK] run_ledger — 停止意图→CANCELLED 收敛 + cancel 幂等 + 对照 FAILED 正确")

# 12) LedgerFeedbackBridge — run_ledger ↔ GEP 持续学习闭环
ldb = RunLedger(Path(tempfile.mkdtemp()) / "fb.jsonl")
# A: 成功；B: 失败(KeyError)；C: 取消（用户叫停）
for rid, phase, err in [("A", RunPhase.COMPLETED, ""),
                        ("B", RunPhase.FAILED, "KeyError: 'x'"),
                        ("C", RunPhase.CANCELLED, "stopped")]:
    ldb.append(RunEvent(rid, RunPhase.RUNNING, payload={"task": "t"}))
    ldb.append(RunEvent(rid, RunPhase.TOOL_CALLING, payload={"skill": "sql_gen"}))
    if phase == RunPhase.COMPLETED:
        ldb.append(RunEvent(rid, RunPhase.COMPLETED, payload={"skill": "sql_gen"}))
    elif phase == RunPhase.FAILED:
        ldb.append(RunEvent(rid, RunPhase.FAILED, payload={"skill": "sql_gen", "error": err}))
    else:
        ldb.cancel(rid, reason="stopped")
bridge = ledger_fb.LedgerFeedbackBridge(ldb)
tr = bridge.traces(skill_id="sql_gen")
assert len(tr) == 2, tr  # 默认排除 CANCELLED
assert len(bridge.traces(skill_id="sql_gen", include_cancelled=True)) == 3
fit = bridge.evaluate_skill("sql_gen")
assert fit.sample_size == 2 and not fit.blocked, fit
summ = bridge.summary()
assert summ["sql_gen"]["runs"] == 3 and summ["sql_gen"]["cancelled"] == 1
# 成功率分母排除主动取消：1 success / (3-1 effective) = 0.5
assert summ["sql_gen"]["success_rate"] == 0.5, summ["sql_gen"]
print("[OK] LedgerFeedbackBridge — 轨迹归集 + CANCELLED 不污染成功率(0.5) + 评估接入 GEP 正确")

# 13) skill_registry — RBAC + 语义版本管理
SkillEntry, SkillLayer, SkillAccessControl = (
    skill.SkillEntry, skill.SkillLayer, skill.SkillAccessControl)
pub = SkillEntry(name="pub-tool", layer=SkillLayer.SKILL, path=Path("/pub"), roles=[])
priv = SkillEntry(name="priv-tool", layer=SkillLayer.SKILL, path=Path("/priv"), roles=["admin", "ops"])
reg_rbac = skill.SkillRegistry()
reg_rbac.entries = [pub, priv]
assert pub.allows(None) is True and priv.allows(None) is False
assert priv.allows("admin") is True and priv.allows("dev") is False
assert [e.name for e in reg_rbac.accessible(None)] == ["pub-tool"]
sac = SkillAccessControl()
assert sac.can_access(priv, "ops").allowed is True
assert sac.can_access(priv, "dev").allowed is False
assert sac.can_access(pub, None).allowed is True  # 公开技能无需角色
# 版本感知去重：同名保留最高版本
v1 = SkillEntry(name="foo", layer=SkillLayer.SKILL, path=Path("/v1"), version="1.0.0")
v2 = SkillEntry(name="foo", layer=SkillLayer.SKILL, path=Path("/v2"), version="1.2.0")
reg_ver = skill.SkillRegistry()
reg_ver.entries = [v1, v2]
removed_v = reg_ver.deduplicate(prefer_version=True)
assert reg_ver.latest_version("foo").version == "1.2.0"
assert "skill:foo@1.0.0" in removed_v, removed_v
# 空哈希守卫：两个空哈希、不同名条目不应被误判重复（回归测试）
e1 = SkillEntry(name="x", layer=SkillLayer.SKILL, path=Path("/1"), content_hash="")
e2 = SkillEntry(name="y", layer=SkillLayer.SKILL, path=Path("/2"), content_hash="")
reg_h = skill.SkillRegistry()
reg_h.entries = [e1, e2]
assert reg_h.deduplicate() == [], "空哈希不得触发误删"
print("[OK] skill_registry — RBAC allows/accessible/AccessControl + 版本去重(保留1.2.0) + 空哈希守卫 正确")

# 14) orchestrator + ledger 集成：成功→COMPLETED，stop→CANCELLED
ld_int = RunLedger(Path(tempfile.mkdtemp()) / "int.jsonl")
creg_ok = CapabilityRegistry()
creg_ok.register_function("echo_ok", lambda task="": f"got:{task}", description="回显")
o_ok = Orchestrator(creg_ok, ledger=ld_int)
res_ok = asyncio.run(o_ok.run("回显一下"))
assert res_ok["ok"] and res_ok["capability"] == "echo_ok"
assert ld_int.last_phase(res_ok["run_id"]) == RunPhase.COMPLETED
# stop 信号：受控退出并被账本收敛为 CANCELLED
ch_int = ControlChannel(run_id="oint")
ch_int.request_stop("端到端停止")
creg_st = CapabilityRegistry()
creg_st.register_function("echo_st", lambda task="": f"got:{task}")
o_st = Orchestrator(creg_st, ledger=ld_int, control=ch_int)
res_st = asyncio.run(o_st.run("回显"))
assert res_st["ok"] is False and res_st["error"] == "stopped"
assert ld_int.last_phase(res_st["run_id"]) == RunPhase.CANCELLED
print("[OK] orchestrator+ledger — 成功→COMPLETED / stop→CANCELLED 端到端闭环 正确")

print("\nALL SMOKE TESTS PASSED")
