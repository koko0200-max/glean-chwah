"""账本学习看板 — 把运行账本(real execution)可视化成技能健康度面板。

为什么需要它
------------
``LedgerFeedbackBridge`` 已经把「执行 → 账本 → 适应度」折成了 ``ExecutionFitness``，
但那是给机器看的（喂给进化器）。人需要一块**看板**：哪些技能在真实运行里表现好、
哪些在退化、哪些被用户叫停——一眼看清，再决定要不要让 SelfTuner 去进化。

设计：
- 只读：只消费账本与适应度，绝不改写（与 bridge 一致）。
- 零依赖自举：优先真实导入 ``gleanchwah``；失败则用 importlib 合成桩加载，
  使本脚本在「缺少 dotenv 等重依赖」的隔离 Python 也能直接跑（供自动化/CI 调用）。
- 单文件 HTML：``render()`` 返回自包含 HTML 字符串，可落盘也可直接预览。

用法::

    python -m gleanchwah.learning.ledger_dashboard --ledger runs.jsonl --out board.html
    # 或在代码里：
    from gleanchwah.learning.ledger_dashboard import render
    html = render(ledger)
"""

from __future__ import annotations

import argparse
import html
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

# ── 导入自举：真实导入优先，失败回退 importlib 合成桩 ─────────────────────────
try:
    from gleanchwah.learning.ledger_feedback import LedgerFeedbackBridge
    from gleanchwah.sandbox.run_ledger import DEFAULT_LEDGER_PATH, RunLedger
except Exception as _exc:  # 隔离环境无 dotenv：合成桩加载
    import importlib
    import importlib.util
    import types

    _ROOT = Path(__file__).resolve().parents[2]
    _PKG = _ROOT / "gleanchwah"

    def _pkg(name: str, sub: str) -> None:
        m = sys.modules.setdefault(name, types.ModuleType(name))
        m.__path__ = [str(_PKG / sub)]
        m.__package__ = name

    def _load(rel: str, modname: str):
        spec = importlib.util.spec_from_file_location(modname, _PKG / rel)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[modname] = mod
        spec.loader.exec_module(mod)
        return mod

    _pkg("gleanchwah", "")
    _pkg("gleanchwah.sandbox", "sandbox")
    _pkg("gleanchwah.learning", "learning")
    _pkg("gleanchwah.learning.gep", "learning/gep")
    _ledger_mod = _load("sandbox/run_ledger.py", "gleanchwah.sandbox.run_ledger")
    _bridge_mod = _load("learning/ledger_feedback.py", "gleanchwah.learning.ledger_feedback")
    RunLedger = _ledger_mod.RunLedger
    LedgerFeedbackBridge = _bridge_mod.LedgerFeedbackBridge
    DEFAULT_LEDGER_PATH = _ledger_mod.DEFAULT_LEDGER_PATH


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def _health_color(success_rate: float, blocked: bool) -> str:
    """绿(健康) → 黄(警戒) → 红(危险/被拦截)。"""
    if blocked:
        return "#c0392b"  # 红：回归门禁拦截
    if success_rate >= 0.8:
        return "#1e8449"  # 绿
    if success_rate >= 0.5:
        return "#b9770e"  # 黄
    return "#c0392b"  # 红


def _row(skill: str, agg: dict, fit: dict, blocked: bool) -> str:
    sr = agg.get("success_rate", 0.0)
    color = _health_color(sr, blocked)
    bar = (
        '<div style="background:#e8e8e8;border-radius:4px;height:14px;width:120px;">'
        f'<div style="background:{color};height:14px;border-radius:4px;width:{sr * 100:.0f}%;"></div></div>'
    )
    badge = '<span style="color:#c0392b;font-weight:600;">⛔ 回归拦截</span>' if blocked else ""
    fitness = fit.get("total", 0.0)
    return (
        "<tr>"
        f"<td style='font-weight:600;'>{html.escape(skill)}</td>"
        f"<td>{agg.get('runs', 0)}</td>"
        f"<td style='color:{color};font-weight:600;'>{_pct(sr)}</td>"
        f"<td>{bar}</td>"
        f"<td>{agg.get('avg_latency_ms', 0.0):.0f} ms</td>"
        f"<td>{agg.get('success', 0)}</td>"
        f"<td>{agg.get('failed', 0)}</td>"
        f"<td>{agg.get('cancelled', 0)}</td>"
        f"<td style='color:{color};font-weight:600;'>{fitness:.3f}</td>"
        f"<td>{badge}</td>"
        "</tr>"
    )


def render(ledger: Any, *, title: str = "GleanChwah 账本学习看板") -> str:
    """把账本渲染为自包含 HTML 看板字符串。

    Args:
        ledger: RunLedger 实例。
        title: 看板标题。
    Returns:
        HTML 字符串（含内联样式，可直接落盘或预览）。
    """
    bridge = LedgerFeedbackBridge(ledger)
    summary = bridge.summary()
    generated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if not summary:
        return (
            "<!doctype html><html lang='zh'><head><meta charset='utf-8'>"
            f"<title>{html.escape(title)}</title></head><body style='font-family:sans-serif;"
            "padding:2rem;color:#333;'>"
            f"<h2>{html.escape(title)}</h2>"
            f"<p style='color:#888;'>生成时间：{generated}</p>"
            "<p style='color:#b9770e;'>⚠️ 账本为空或尚未产生终态运行，暂无可展示数据。</p>"
            "</body></html>"
        )

    rows = []
    total_runs = 0
    total_ok = 0
    blocked_n = 0
    for skill, agg in sorted(summary.items(), key=lambda kv: kv[1].get("success_rate", 0.0)):
        total_runs += agg.get("runs", 0)
        total_ok += agg.get("success", 0)
        fit_obj = bridge.evaluate_skill(skill)
        # 拦截标记以 summary 口径为准（agg.blocked 已正确统计 BLOCKED 终态），
        # 而非 fit_obj.blocked —— 后者因 evaluate_skill 默认排除 BLOCKED 轨迹而恒为 False。
        blocked = agg.get("blocked", 0) > 0
        blocked_n += 1 if blocked else 0
        fit_dict = {
            "total": fit_obj.total,
            "sample_size": fit_obj.sample_size,
            "confidence": fit_obj.confidence,
            "blocked": blocked,
            "detail": fit_obj.detail,
        }
        rows.append(_row(skill, agg, fit_dict, blocked))

    overall = _pct(total_ok / total_runs) if total_runs else "0%"
    body = (
        "<!doctype html><html lang='zh'><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title></head>"
        "<body style='font-family:-apple-system,Segoe UI,sans-serif;padding:1.5rem;"
        "color:#222;background:#fafafa;'>"
        f"<h2 style='margin-bottom:.2rem;'>{html.escape(title)}</h2>"
        f"<p style='color:#888;margin-top:0;'>生成时间：{generated}</p>"
        "<div style='display:flex;gap:1rem;margin-bottom:1rem;'>"
        f"<div style='background:#fff;border:1px solid #ddd;border-radius:8px;padding:.8rem 1.2rem;'>"
        f"<div style='font-size:1.6rem;font-weight:700;'>{len(summary)}</div><div style='color:#888;'>技能数</div></div>"
        f"<div style='background:#fff;border:1px solid #ddd;border-radius:8px;padding:.8rem 1.2rem;'>"
        f"<div style='font-size:1.6rem;font-weight:700;'>{total_runs}</div><div style='color:#888;'>总运行</div></div>"
        f"<div style='background:#fff;border:1px solid #ddd;border-radius:8px;padding:.8rem 1.2rem;'>"
        f"<div style='font-size:1.6rem;font-weight:700;color:#1e8449;'>{overall}</div><div style='color:#888;'>整体成功率</div></div>"
        f"<div style='background:#fff;border:1px solid #ddd;border-radius:8px;padding:.8rem 1.2rem;'>"
        f"<div style='font-size:1.6rem;font-weight:700;color:#c0392b;'>{blocked_n}</div><div style='color:#888;'>回归拦截</div></div>"
        "</div>"
        "<table style='border-collapse:collapse;width:100%;background:#fff;"
        "border:1px solid #ddd;border-radius:8px;overflow:hidden;'>"
        "<thead><tr style='background:#f0f0f0;text-align:left;'>"
        "<th style='padding:.6rem;'>技能</th><th>运行</th><th>成功率</th><th>分布</th>"
        "<th>平均耗时</th><th>成功</th><th>失败</th><th>取消</th><th>适应度</th><th>状态</th>"
        "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
        "<p style='color:#888;font-size:.8rem;margin-top:.8rem;'>"
        "成功率分母排除主动取消(CANCELLED)；适应度来自 LedgerFeedbackBridge → ExecutionFitness。"
        "</p>"
        "</body></html>"
    )
    return body


def main(argv: list[str] | None = None) -> int:
    """CLI：生成账本学习看板 HTML。"""
    default_ledger = DEFAULT_LEDGER_PATH
    p = argparse.ArgumentParser(description="生成 GleanChwah 账本学习看板 (HTML)")
    p.add_argument("--ledger", default=str(default_ledger), help="RunLedger JSONL 路径")
    p.add_argument(
        "--out", default="", help="输出 HTML 路径（默认与账本同目录 ledger_dashboard.html）"
    )
    p.add_argument("--title", default="GleanChwah 账本学习看板", help="看板标题")
    args = p.parse_args(argv)

    ledger_path = Path(args.ledger).expanduser()
    if not ledger_path.exists():
        print(f"⚠️ 账本不存在：{ledger_path}（将生成空看板）")
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        ledger_path.touch()
    ledger = RunLedger(str(ledger_path))
    out_path = Path(args.out) if args.out else ledger_path.parent / "ledger_dashboard.html"
    html_str = render(ledger, title=args.title)
    out_path.write_text(html_str, encoding="utf-8")
    print(f"✅ 看板已生成：{out_path} （{len(ledger.all_run_ids())} 条运行记录）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
