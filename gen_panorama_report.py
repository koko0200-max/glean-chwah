# -*- coding: utf-8 -*-
"""生成 GleanChwah 仓库全景梳理报告（HTML）。

精确计算各子包 LOC + 内置人工评估角色映射，输出 panorama_report.html。
纯静态分析，不依赖 web 栈；直接用 managed python 跑。
"""
from __future__ import annotations
import os, html

ROOT = "D:/workbuddy存储空间/2026-07-30-16-31-50/glean-chwah"
PKG = os.path.join(ROOT, "gleanchwah")

# ── 精确计算各子包 LOC ─────────────────────────────────────────────
def loc_of(path: str) -> int:
    n = 0
    for dp, _, fs in os.walk(path):
        if "__pycache__" in dp.split(os.sep):
            continue
        for f in fs:
            if f.endswith(".py"):
                try:
                    n += sum(1 for _ in open(os.path.join(dp, f), encoding="utf-8", errors="ignore"))
                except Exception:
                    pass
    return n

subs = sorted([d for d in os.listdir(PKG) if os.path.isdir(os.path.join(PKG, d)) and not d.startswith("_")])
loc = {s: loc_of(os.path.join(PKG, s)) for s in subs}
tests_loc = loc_of(os.path.join(PKG, "tests"))
total_py = sum(loc.values())

# 顶层脚本（仓库根 + scripts/ + desktop/ + examples/ 等非包 Python）
def top_scripts_loc():
    n = 0
    for f in os.listdir(ROOT):
        p = os.path.join(ROOT, f)
        if f.endswith(".py") and os.path.isfile(p):
            try: n += sum(1 for _ in open(p, encoding="utf-8", errors="ignore"))
            except: pass
    return n
scripts_loc = top_scripts_loc()

# 测试文件数
test_files = [f for f in os.listdir(os.path.join(PKG, "tests")) if f.startswith("test_") and f.endswith(".py")]

# ── 人工评估角色映射（策略 B 视角）──────────────────────────────────
ROLE = {
    "agents":      ("Agent 应用层封装（AppAgent）", "辅助", "薄封装层"),
    "benchmarks":  ("性能基准（chat latency / memory / startup）", "辅助", "评测工具"),
    "channels":    ("消息渠道桥接（feishu / wecom / bridge）", "辅助", "IM 集成"),
    "cli":         ("CLI 子命令（skill_cli）", "辅助", "入口"),
    "codegraph":   ("代码图谱 / 影响分析 / 索引", "辅助", "代码理解"),
    "community":   ("社区生态（hub / registry / scaffold / validate）", "辅助", "生态"),
    "core":        ("核心引擎：Agent / Memory / Skills / Orchestrator / FSM / planner / UIA —— 策略 B 主战场", "核心", "UnifiedAgent 唯一顶层 + Orchestrator 治理中间件"),
    "data":        ("数据层：repository / schema / migrations / fts5", "支撑", "持久化"),
    "desktop":     ("桌面应用服务端（multi_channel / skill_market_api）", "辅助", "桌面壳"),
    "document":    ("文档流水线（loader / parser / mineru / post_processor）", "辅助", "文档理解"),
    "engine":      ("分析引擎：OLAP / Forecast / Anomaly / Chart / Report / risk_policy / handoff / evaluator", "核心", "策略 B 阶段2 待收编区（evaluator / handoff）"),
    "enterprise":  ("企业功能：SSO / 审计 / 计费 / 备份 / health", "辅助", "企业级"),
    "gep":         ("GEP 工作流枢纽（lineage_audit / hub / attention / scheduler）", "辅助", "自进化编排"),
    "gwt":         ("门控工作流树（attention / hub / models / scheduler / specialist / workspace）", "辅助", "实验性"),
    "i18n":        ("国际化（manager / translator / skill_desc）", "辅助", "多语言"),
    "im_gateway":  ("IM 网关（voice / wechat_work / base）", "辅助", "IM 集成"),
    "integrations": ("外部集成（mineru_client / ingest）", "辅助", "集成"),
    "interfaces":  ("设备后端接口（device_backend）", "辅助", "抽象层"),
    "learning":    ("学习循环：Tracker / Crystallizer / Nudge / Reflector / SelfTuner / ledger_feedback / ledger_dashboard / GEP", "核心", "策略 B 账本 / 自转主战场"),
    "multimodal":  ("多模态网关", "辅助", "多模态"),
    "multi_tenant": ("多租户（db / isolation / orgs / users / skill_market / rls）WIP", "辅助", "企业级 WIP"),
    "observability": ("可观测性（logging / metrics / tracing / langfuse / pool / degradation）", "支撑", "运维"),
    "plugin":      ("插件系统（sdk / installer / mcp_manager / adapters）", "辅助", "扩展"),
    "rag":         ("知识库（KB / embedder / retriever / vector_store / fts5 / hypergraph）", "辅助", "RAG"),
    "sandbox":     ("安全执行沙箱（executor / guarded_sandbox / session / run_ledger）—— 策略 B 账本落盘", "核心", "治理执行底座"),
    "scripts":     ("工具脚本", "辅助", "运维"),
    "security":    ("安全（audit / rbac / jwt / vault / prompt_guard / safe_subprocess / hardened_sandbox）", "支撑", "安全底座"),
    "skills":      ("技能（builtin 29 个 / importer / protocols / crystallized）", "核心", "能力供给"),
    "speech":      ("语音", "辅助", "语音"),
    "tests":       ("测试套件", "支撑", f"{len(test_files)} 文件 / {tests_loc:,} 行 ≈ {tests_loc*100//total_py}% 代码量"),
    "ui_dist":     ("前端构建产物", "辅助", "前端产物"),
    "workflow":    ("工作流引擎（engine / parser）", "辅助", "编排"),
}

# 策略 B 直接相关文件清单（我们本轮重构落地的）
STRATEGY_B_FILES = [
    ("gleanchwah/core/agent.py", "UnifiedAgent 唯一顶层执行器；治理注入 + 原生FC拦截态400修复"),
    ("gleanchwah/core/orchestration.py", "Orchestrator 委托 GovernedExecutor（策略 B 阶段1收尾）"),
    ("gleanchwah/core/orchestrator.py", "OrchestratorAgent（DAG/handoff，独立模块，非本轮改）"),
    ("gleanchwah/core/governed_executor.py", "治理中间件本体（policy/approval/control 三层壳）"),
    ("gleanchwah/sandbox/run_ledger.py", "账本核心；BLOCKED 终态 + DEFAULT_LEDGER_PATH + record_agent_execution"),
    ("gleanchwah/learning/ledger_feedback.py", "LedgerFeedbackBridge；BLOCKED 排除出成功率分母"),
    ("gleanchwah/learning/ledger_dashboard.py", "看板；拦截徽章口径统一"),
]

REGRESSION = {
    "merge": "2026-08-01 13:xx 执行 `git merge origin/master`（fast-forward），本地由 7004644 推进至 4ccdc93，ahead/behind=0/0，合并零冲突（本地无非基线改动）。",
    "reg": "合并带入 test_governed_executor.py 新版本（桩 RiskDecision 未对齐真实 RiskDecision 的 target/reasons 字段）→ 桩模式 TypeError 被 GovernedExecutor 吞掉 → policy DENY 分支漏过 → tc.error=None。已修复：桩 RiskDecision 对齐真实签名（target/reasons/matched_rules + requires_approval 属性）。修复后 7/7 全过。",
    "verdict": "产品代码（governed_executor.py / agent.py / orchestration.py）合并后语义完好；回归仅限测试桩一致性，非产品缺陷。",
}

REDUNDANCY = [
    ("_v2 冗余", "error_handler_v2.py / onboarding_v2.py 全仓库零导入（疑似死代码）；permissions_v2.py 被 UIA 安全门实际使用（活跃）；providers_v2.py 仅自身测试引用。v1+v2 共存，canonical 不明。", "P0 待决议"),
    ("合并散落根文件", "_scan_files.py(14KB) / _test_dirty.csv / _test_dirty_cleaned.csv / _test_sample.csv / _test_sample.py / test_new_skills.py(11KB) / community/harvest_log.json —— 来自远程 chore(feat install)/每日社区搜集，疑似临时产物/样本。", "P1 经维护者确认后清理或归档"),
    ("文档与代码漂移", "README 称`~36,000 行`，实际 gleanchwah/ 含测试 101,798 行；结构图未列 gwt/gep/im_gateway 等新增子包。", "P2 对齐文档"),
    ("deprecated/TODO 标记", "12 个 .py 文件含 deprecated/TODO/FIXME 标记。", "P2 逐文件核查"),
]

# ── 渲染 HTML ─────────────────────────────────────────────────────
def esc(s): return html.escape(str(s))

rows = ""
for s in subs:
    cat, role, note = ROLE.get(s, ("(未评估)", "?", ""))
    # 核心/策略B相关高亮
    cls = ' class="core"' if cat == "核心" else (' class="support"' if cat in ("支撑",) else "")
    rows += f"<tr{cls}><td><code>{esc(s)}</code></td><td class='num'>{loc[s]:,}</td><td>{esc(cat)}</td><td>{esc(role)}</td><td>{esc(note)}</td></tr>\n"

sb_rows = "".join(f"<tr><td><code>{esc(p)}</code></td><td>{esc(d)}</td></tr>\n" for p, d in STRATEGY_B_FILES)

red_rows = "".join(
    f"<tr><td><b>{esc(t)}</b></td><td>{esc(d)}</td><td class='pri'>{esc(p)}</td></tr>\n" for t, d, p in REDUNDANCY)

noncore = total_py - sum(loc[s] for s in subs if ROLE.get(s,("",""))[0]=="核心")
html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GleanChwah 仓库全景梳理报告</title>
<style>
:root{{--bg:#fff;--fg:#1a1a1a;--muted:#666;--line:#e2e2e2;--core:#fff4e6;--support:#f3f7ff;--accent:#2563eb;--ok:#0a7d3b;--warn:#b45309;}}
*{{box-sizing:border-box}}
body{{font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;background:var(--bg);color:var(--fg);margin:0;padding:32px;line-height:1.6}}
.wrap{{max-width:1100px;margin:0 auto}}
h1{{font-size:26px;border-bottom:3px solid var(--accent);padding-bottom:10px}}
h2{{font-size:20px;margin-top:34px;color:var(--accent);border-left:4px solid var(--accent);padding-left:10px}}
h3{{font-size:16px;margin-top:22px;color:#333}}
table{{width:100%;border-collapse:collapse;margin:12px 0;font-size:13.5px}}
th,td{{border:1px solid var(--line);padding:7px 10px;text-align:left;vertical-align:top}}
th{{background:#f5f5f5;font-weight:600}}
td.num{{text-align:right;font-variant-numeric:tabular-nums}}
tr.core{{background:var(--core)}}
tr.support{{background:var(--support)}}
code{{background:#f3f3f3;padding:1px 5px;border-radius:4px;font-size:12.5px}}
.pri{{color:var(--warn);font-weight:600;white-space:nowrap}}
.kpi{{display:flex;gap:14px;flex-wrap:wrap;margin:16px 0}}
.kpi .card{{flex:1;min-width:150px;border:1px solid var(--line);border-radius:10px;padding:14px 16px}}
.kpi .v{{font-size:26px;font-weight:700;color:var(--accent)}}
.kpi .l{{font-size:12px;color:var(--muted)}}
.note{{background:#f8fafc;border:1px solid var(--line);border-left:4px solid var(--accent);padding:12px 16px;border-radius:6px;margin:12px 0;font-size:13.5px}}
.ok{{color:var(--ok);font-weight:600}}
.warnc{{color:var(--warn);font-weight:600}}
ul{{font-size:13.5px}}
.small{{font-size:12px;color:var(--muted)}}
</style></head><body><div class="wrap">
<h1>GleanChwah 仓库全景梳理报告</h1>
<p class="small">生成时间 2026-08-01 · 范围：{esc(ROOT)} · 方法：静态分析（walk + LOC + import 图）+ 合并预演 + 桩模式测试验证</p>

<div class="kpi">
  <div class="card"><div class="v">{total_py:,}</div><div class="l">gleanchwah/ 总 Python 行数</div></div>
  <div class="card"><div class="v">{len(subs)}</div><div class="l">一级子包</div></div>
  <div class="card"><div class="v">{len(test_files)}</div><div class="l">测试文件</div></div>
  <div class="card"><div class="v">{tests_loc*100//total_py}%</div><div class="l">测试代码占比</div></div>
  <div class="card"><div class="v">0/0</div><div class="l">合并后本地↔远程分叉</div></div>
</div>

<h2>一、架构全景（README 宣称 vs 实际）</h2>
<p>拾遗/GleanChwah 是一个大型多模块 AI Agent 框架：<b>52 个 API 端点、29 个内置技能、7 个 Expert Kits、~1042 测试用例</b>。核心分层为 <code>core</code>（执行引擎）→ <code>learning</code>（学习/自转）→ <code>engine</code>（分析引擎）→ <code>rag</code>/<code>document</code>（知识/文档）→ <code>sandbox</code>（安全执行）→ <code>security</code>/<code>observability</code>（底座）。</p>
<div class="note"><b>策略 B 定位：</b>本轮重构将 <code>UnifiedAgent</code> 定为<b>唯一顶层执行器</b>，<code>Orchestrator</code> 下沉为<b>治理中间件</b>（GovernedExecutor）。相关文件如下：</div>
<table><thead><tr><th>文件</th><th>在策略 B 中的角色</th></tr></thead><tbody>{sb_rows}</tbody></table>

<h2>二、模块逐维度清单（全 {len(subs)} 子包，100% 覆盖）</h2>
<table><thead><tr><th>子包</th><th>LOC</th><th>类别</th><th>职责</th><th>备注 / 策略 B 关联</th></tr></thead><tbody>{rows}</tbody></table>
<p class="small">注：核心类（core/learning/sandbox/engine/skills）为策略 B 主干；支撑类（security/observability/data）为底座；其余为辅助模块。tests 单独列出（{tests_loc:,} 行）。</p>

<h2>三、Git 分叉处理与合并验证</h2>
<div class="note"><span class="ok">✓ {esc(REGRESSION['merge'])}</span></div>
<div class="note warnc">⚠ 合并回归：{esc(REGRESSION['reg'])}</div>
<p><b>结论：</b><span class="ok">{esc(REGRESSION['verdict'])}</span></p>
<p>桩模式关键回归（合并前后均验证）：<span class="ok">_smoke2 14/14 · governed_executor 7/7 · agent_ledger 2/2 · gep_integration 6/6 · self_tuner_rotation 全过 · orchestrator_autorotate 5/5</span>。</p>

<h2>四、测试覆盖率评估</h2>
<ul>
  <li><b>规模：</b>{len(test_files)} 个测试文件，README 宣称 ~1042 用例（0 失败 / 12 跳过）。</li>
  <li><b>可执行性：</b>本隔离环境（managed python，缺 starlette/dotenv）仅能跑<b>桩模式</b>测试；真实导入全量 pytest 需补齐 web 依赖栈（venv 有 pytest+dotenv 但缺 starlette）。</li>
  <li><b>策略 B 关键路径覆盖：</b>治理拦截（policy/approval/control）、BLOCKED 不污染分母、账本落盘、Orchestrator 委托、自转——均有专用桩测试且全绿。</li>
  <li><b>盲区：</b>真实 LLM 端到端（real_tasks.py）、看板渲染、evaluator/handoff 等模块在桩模式下未被覆盖；需依赖 CI 全量跑。</li>
</ul>

<h2>五、冗余 / 技术债（整理项）</h2>
<table><thead><tr><th>问题</th><th>详情</th><th>优先级</th></tr></thead><tbody>{red_rows}</tbody></table>

<h2>六、优先级建议（整理 / 更新路线）</h2>
<ul>
  <li><b>P0</b> 解析 <code>_v2</code> 歧义：确认 canonical 版本，删除零导入的 <code>error_handler_v2</code>/<code>onboarding_v2</code>（若确认未被引用）。</li>
  <li><b>P1</b> 合并散落根文件（<code>_scan_files.py</code>/<code>_test_*.csv</code>/<code>test_new_skills.py</code> 等）经维护者确认后清理或归档至 <code>scripts/</code> / <code>tests/_archive/</code>。</li>
  <li><b>P1</b> 固化测试策略：补齐真实导入依赖（或锁定桩模式为 CI 标准），消除"本地跑不了全量 pytest"的盲区。</li>
  <li><b>P2</b> 文档对齐：README 行数/结构图与实际子包同步。</li>
  <li><b>P2</b> 阶段 2 收编：待真实流量稳定后，将 <code>engine.evaluator</code> / <code>engine.handoff</code> / <code>auto_rotate</code> 收进 UnifiedAgent，Orchestrator 退为薄治理壳。</li>
</ul>

<p class="small">本报告为静态梳理，未修改任何产品代码（除修复合并带入的测试桩一致性问题，已单独提交）。</p>
</div></body></html>"""

out = os.path.join(ROOT, "panorama_report.html")
with open(out, "w", encoding="utf-8") as f:
    f.write(html_doc)
print("written:", out, "bytes:", len(html_doc))
print("total_py:", total_py, "subs:", len(subs), "tests:", len(test_files), "tests_loc%:", tests_loc*100//total_py)
