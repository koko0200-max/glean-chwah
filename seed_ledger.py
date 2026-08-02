# -*- coding: utf-8 -*-
"""seed_ledger.py — 最小驱动：用真实 UnifiedAgent.run → 治理 → 落账 链路，
跑几个代表性技能，把默认账本从 0 填到有数据。

桩模式加载：绕过 gleanchwah/__init__.py 的 web 依赖（dotenv/starlette），
仅加载 run() 需要的纯逻辑子模块到 sys.modules。

用法：
    python seed_ledger.py            # 追加式播种
    python seed_ledger.py --reset    # 清空旧账本后重新播种（从 0 开始）
"""
from __future__ import annotations

import argparse
import asyncio
import importlib.util
import sys
import types
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PKG = ROOT / "gleanchwah"


# ── 桩加载：预置空包 + 按依赖顺序加载纯逻辑子模块 ──────────────────────────
def _pkg(name: str) -> types.ModuleType:
    m = types.ModuleType(name)
    m.__path__ = [str(PKG / name.replace(".", "/"))]
    m.__package__ = name
    sys.modules[name] = m
    return m


_g = _pkg("gleanchwah")
_g.engine = _pkg("gleanchwah.engine")
_g.sandbox = _pkg("gleanchwah.sandbox")
_g.core = _pkg("gleanchwah.core")


def _load(rel: str, mod: str):
    spec = importlib.util.spec_from_file_location(mod, PKG / rel)
    mod_ = importlib.util.module_from_spec(spec)
    sys.modules[mod] = mod_
    spec.loader.exec_module(mod_)
    return mod_


risk = _load("engine/risk_policy.py", "gleanchwah.engine.risk_policy")
ledger = _load("sandbox/run_ledger.py", "gleanchwah.sandbox.run_ledger")
_load("engine/control_signals.py", "gleanchwah.engine.control_signals")
types_mod = _load("types.py", "gleanchwah.types")
_load("core/governed_executor.py", "gleanchwah.core.governed_executor")
_load("core/skill_executor.py", "gleanchwah.core.skill_executor")
agent_mod = _load("core/agent.py", "gleanchwah.core.agent")

RunLedger = ledger.RunLedger
DEFAULT_LEDGER_PATH = ledger.DEFAULT_LEDGER_PATH
RunPhase = ledger.RunPhase
RunEvent = ledger.RunEvent
ToolCall = types_mod.ToolCall
AgentConfig = types_mod.AgentConfig
UnifiedAgent = agent_mod.UnifiedAgent
RiskLevel = risk.RiskLevel
RiskDecision = risk.RiskDecision


# ── 自定义 policy：拦截危险技能，其余放行 ──
class SeedPolicy:
    """代表性治理策略：仅封禁少数危险技能名，其余一律放行。"""

    DENY = {"rm", "delete_db", "shutdown"}

    def evaluate(self, action: str) -> RiskDecision:
        name = action.split(":", 1)[-1] if ":" in action else action
        if name in self.DENY:
            return RiskDecision(
                level=RiskLevel.DENY,
                target=action,
                reasons=[f"封禁技能 '{name}'（代表性危险操作）"],
            )
        return RiskDecision(level=RiskLevel.ALLOW, target=action, reasons=[])


# ── 代表性技能（真实本地函数；经 SkillExecutorChain 的 DirectSkillExecutor 执行）──
def _calc(expr: str) -> str:
    # 受限 eval：清空内置函数，仅允许基本算术
    return str(eval(expr, {"__builtins__": {}}, {}))


def _file_read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _weather(city: str) -> str:
    return f"{city} 晴 25°C（mock）"


def _boom(msg: str) -> str:
    raise RuntimeError(f"模拟技能失败: {msg}")


def _file_write(path: str, content: str) -> str:
    return f"written {len(content)} chars to {path} (mock)"


def _web_search(q: str) -> str:
    return f"搜索 '{q}' 返回 3 条结果 (mock)"


def _db_query(sql: str) -> str:
    raise RuntimeError(f"数据库连接失败: {sql}")


def _translate(text: str, to: str) -> str:
    return f"[{to}] {text} (mock)"


def _summarize(text: str) -> str:
    return f"摘要: {text[:20]}... (mock)"


class _Skill:
    def __init__(self, fn):
        self._fn = fn

    async def run(self, **args):
        return self._fn(**args)


class FakeSkills:
    def __init__(self, table):
        self._t = table

    def get(self, name):
        return self._t.get(name)

    def list(self):
        return []

    def use(self, name):
        pass


class FakeModelFactory:
    """按 scenario 首轮返回 ```tool 块；反馈轮（含工具结果）返回收尾文本结束循环。"""

    def __init__(self):
        self.last_usage = {"total_tokens": 12}
        self.pending_block = None

    async def chat(self, *, provider, model, messages, temperature, max_tokens):
        for m in messages:
            if m.get("role") == "user" and "Tool execution results" in m.get("content", ""):
                return "已完成，请查看上方工具结果。"
        block = self.pending_block
        self.pending_block = None
        return block


# ── 场景设计（覆盖 COMPLETED / FAILED / BLOCKED / 多技能拆分）──
SCENARIOS = [
    ("计算 2+2", '```tool\ncalculator\n{"expr": "2+2"}```', "单技能成功(COMPLETED)"),
    ("读取缺失文件", '```tool\nfile_read\n{"path": "C:/nope/missing.txt"}```', "单技能失败(FAILED)"),
    ("查天气", '```tool\nweather\n{"city": "杭州"}```', "单技能成功(COMPLETED)"),
    ("写文件", '```tool\nfile_write\n{"path": "out.txt", "content": "hello"}```', "单技能成功(COMPLETED)"),
    ("搜索", '```tool\nweb_search\n{"q": "中财化建业"}```', "单技能成功(COMPLETED)"),
    ("数据库查询", '```tool\ndb_query\n{"sql": "SELECT * FROM orders"}```', "单技能失败(FAILED)"),
    ("翻译", '```tool\ntranslate\n{"text": "你好", "to": "en"}```', "单技能成功(COMPLETED)"),
    ("总结", '```tool\nsummarize\n{"text": "很长的内容..."}```', "单技能成功(COMPLETED)"),
    ("多技能组合", '```tool\ncalculator\n{"expr": "10*3"}\n```\n```tool\nweather\n{"city": "上海"}```',
     "一次运行拆两条(多技能归集)"),
    ("删除数据库(危险)", '```tool\nrm\n{"target": "prod_db"}```', "治理拦截(BLOCKED)"),
    ("故意触发失败", '```tool\nboom\n{"msg": "炸了"}```', "单技能失败(FAILED)"),
]


async def drive_one(agent, mf, query, tool_block):
    mf.pending_block = tool_block
    await agent.run(query)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="清空现有账本后重新播种（从 0 开始）")
    args = ap.parse_args()

    ledger_path = DEFAULT_LEDGER_PATH
    if args.reset and ledger_path.exists():
        ledger_path.unlink()
        print(f"[reset] 已清空旧账本: {ledger_path}")

    print(f"目标账本: {ledger_path}")

    skill_table = {
        "calculator": _Skill(_calc),
        "file_read": _Skill(_file_read),
        "weather": _Skill(_weather),
        "file_write": _Skill(_file_write),
        "web_search": _Skill(_web_search),
        "db_query": _Skill(_db_query),
        "translate": _Skill(_translate),
        "summarize": _Skill(_summarize),
        "boom": _Skill(_boom),
        # rm 不会被真正执行——policy 在治理层就拦截了
        "rm": _Skill(lambda target: f"deleted {target}"),
    }
    skills = FakeSkills(skill_table)
    mf = FakeModelFactory()
    cfg = AgentConfig(id="seed-driver", model="stub", model_provider="stub")
    agent = UnifiedAgent(
        config=cfg,
        model_factory=mf,
        memory=None,
        skills=skills,
        event_bus=None,
        ledger_path=ledger_path,   # 真实默认账本路径
        policy=SeedPolicy(),       # 治理：拦截 rm 等危险技能 → BLOCKED
    )

    async def _run():
        for query, block, desc in SCENARIOS:
            await drive_one(agent, mf, query, block)
            print(f"  - 已跑: {desc}")

    asyncio.run(_run())

    # ── 统计落账结果 ──
    print("\n=== 账本统计 ===")
    text = ledger_path.read_text(encoding="utf-8")
    rows = [RunEvent.from_line(l) for l in text.splitlines() if l.strip()]
    rows = [r for r in rows if r]
    phases = Counter(r.phase.value for r in rows)
    terminal = Counter(r.phase.value for r in rows if r.phase.is_terminal)
    skills_cnt = Counter(r.payload.get("skill") for r in rows if r.payload.get("skill"))
    print(f"事件总数: {len(rows)}")
    print(f"全部相位分布: {dict(phases)}")
    print(f"终态分布    : {dict(terminal)}")
    print(f"技能分布    : {dict(skills_cnt)}")
    print(f"\n看板可见路径: {ledger_path}")


if __name__ == "__main__":
    main()
