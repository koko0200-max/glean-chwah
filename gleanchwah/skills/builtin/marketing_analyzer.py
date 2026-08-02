"""marketing_analyzer - Marketing data analysis skill.

Ported and adapted from alirezarezvani/claude-skills (marketing category).

Provides marketing-specific analysis: campaign ROI, customer segmentation
(RFM), conversion funnel, channel attribution, and trend analysis.
Tailored for 产销分析 and 市场营销数据支持 scenarios.
"""

from __future__ import annotations

import csv
import statistics
from pathlib import Path
from typing import Any

skill_meta = {
    "name": "marketing_analyzer",
    "description": "Marketing analysis: campaign ROI, RFM segmentation, conversion funnel, channel attribution",
    "category": "business",
    "version": "1.0.0",
    "source": "adapted from alirezarezvani/claude-skills marketing category",
    "license": "MIT",
}


async def execute(args: dict, context: dict) -> str:
    """Run a marketing analysis.

    Args:
      - action (str): "rfm" | "funnel" | "campaign_roi" | "channel" | "trend" | "summary" (required)
      - file_path (str): Path to sales/customer data CSV (required for most actions)
      - customer_col (str): Column name for customer ID
      - date_col (str): Column name for transaction date
      - amount_col (str): Column name for transaction amount
      - channel_col (str): Column name for sales channel
      - campaign_col (str): Column name for campaign name
      - cost_col (str): Column name for campaign cost
      - revenue_col (str): Column name for campaign revenue
      - output_format (str): "markdown" | "json" (default "markdown")

    Returns:
        Marketing analysis report.
    """
    action = args.get("action", "").strip()
    if not action:
        return (
            "❌ No action specified. Use: rfm | funnel | campaign_roi | channel | trend | summary"
        )

    logger = context.get("logger")
    if logger:
        logger.info("marketing_analyzer: action=%s", action)

    if action == "rfm":
        return _rfm_analysis(args)
    elif action == "funnel":
        return _funnel_analysis(args)
    elif action == "campaign_roi":
        return _campaign_roi(args)
    elif action == "channel":
        return _channel_analysis(args)
    elif action == "trend":
        return _trend_analysis(args)
    elif action == "summary":
        return _marketing_summary(args)
    else:
        return f"❌ Unknown action: {action}"


def _load_data(file_path: str) -> list[dict[str, str]]:
    """Load CSV data."""
    path = Path(file_path)
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _rfm_analysis(args: dict) -> str:
    """RFM customer segmentation: Recency, Frequency, Monetary."""
    file_path = args.get("file_path", "")
    if not file_path:
        return "❌ file_path is required for RFM analysis."
    customer_col = args.get("customer_col", "customer_id")
    date_col = args.get("date_col", "date")
    amount_col = args.get("amount_col", "amount")

    data = _load_data(file_path)
    if not data:
        return "❌ Could not load data."

    customers, all_dates = _aggregate_customers(data, customer_col, date_col, amount_col)
    if not customers:
        return "❌ No valid customer records found."

    segments = _compute_rfm_segments(customers, all_dates)
    return _format_rfm_report(customers, all_dates, segments)


def _aggregate_customers(
    data: list[dict],
    customer_col: str,
    date_col: str,
    amount_col: str,
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    customers: dict[str, dict[str, Any]] = {}
    all_dates: list[str] = []
    for row in data:
        cid = row.get(customer_col, "")
        if not cid:
            continue
        if cid not in customers:
            customers[cid] = {"dates": [], "total": 0.0, "count": 0}
        date_val = row.get(date_col, "")
        customers[cid]["dates"].append(date_val)
        all_dates.append(date_val)
        try:
            customers[cid]["total"] += float(row.get(amount_col, "0").replace(",", ""))
        except (ValueError, TypeError):
            pass
        customers[cid]["count"] += 1
    return customers, all_dates


def _compute_rfm_segments(
    customers: dict[str, dict[str, Any]],
    all_dates: list[str],
) -> dict[str, list[str]]:
    max_date = max(all_dates) if all_dates else ""
    recencies, frequencies, monetaries = [], [], []
    for cid, info in customers.items():
        last_purchase = max(info["dates"]) if info["dates"] else ""
        recency = _date_diff_days(last_purchase, max_date) if max_date else 0
        recencies.append((cid, recency))
        frequencies.append((cid, info["count"]))
        monetaries.append((cid, info["total"]))

    r_scores = _score_quartiles(recencies, reverse=True)
    f_scores = _score_quartiles(frequencies)
    m_scores = _score_quartiles(monetaries)

    segments: dict[str, list[str]] = {}
    for cid in customers:
        segment = _rfm_segment(r_scores.get(cid, 1), f_scores.get(cid, 1), m_scores.get(cid, 1))
        segments.setdefault(segment, []).append(cid)
    return segments


def _format_rfm_report(
    customers: dict[str, dict[str, Any]],
    all_dates: list[str],
    segments: dict[str, list[str]],
) -> str:
    lines = [
        "# RFM 客户分群分析",
        "",
        f"**分析客户数:** {len(customers)}",
        f"**时间范围:** {min(all_dates) if all_dates else '?'} ~ {max(all_dates) if all_dates else '?'}",
        "",
        "## 客户分群结果",
        "",
        "| 分群 | R分 | F分 | M分 | 客户数 | 占比 | 特征 |",
        "|------|-----|-----|-----|--------|------|------|",
    ]

    seg_descriptions = {
        "Champions": "最近购买+高频+高额 — 最佳客户",
        "Loyal": "高频+高额 — 忠诚客户",
        "Potential Loyalist": "近期购买+中频 — 潜力客户",
        "New Customers": "最近首次购买 — 新客户",
        "Promising": "近期购买但频次低 — 有望提升",
        "Need Attention": "中等R/F/M — 需要关注",
        "About to Sleep": "R/F/M均偏低 — 即将流失",
        "At Risk": "曾高频高额但近期未购 — 有流失风险",
        "Can't Lose Them": "高频高额但很久未购 — 不可流失",
        "Hibernating": "长期未购+低频低额 — 休眠客户",
        "Lost": "极低R/F/M — 流失客户",
    }

    for seg, cids in sorted(segments.items(), key=lambda x: -len(x[1])):
        pct = len(cids) / len(customers) * 100
        desc = seg_descriptions.get(seg, "")
        lines.append(f"| {seg} | — | — | — | {len(cids)} | {pct:.1f}% | {desc} |")

    lines.extend(
        [
            "",
            "## 分群策略建议",
            "",
            "| 分群 | 建议策略 |",
            "|------|---------|",
            "| Champions | VIP服务, 推荐新品, 口碑传播 |",
            "| Loyal | 积分奖励, 会员权益, 交叉销售 |",
            "| Potential Loyalist | 会员升级, 个性化推荐 |",
            "| New Customers | 欢迎礼包, 首单优惠, 引导复购 |",
            "| At Risk | 召回活动, 专属优惠, 满意度调查 |",
            "| Can't Lose Them | 高级召回, 电话回访, 特殊关怀 |",
            "| Hibernating/Lost | 低成本批量触达, 暂不投入资源 |",
        ]
    )
    return "\n".join(lines)


def _funnel_analysis(args: dict) -> str:
    """Conversion funnel analysis."""
    stages = args.get("stages", [])
    if not stages:
        return "❌ stages is required. Provide as list of {name, count}."

    total = stages[0].get("count", 0) if stages else 1
    lines = [
        "# 转化漏斗分析",
        "",
        f"**总进入数:** {total}",
        "",
        "| 阶段 | 数量 | 转化率 | 累计转化率 | 流失数 | 流失率 |",
        "|------|------|--------|-----------|--------|--------|",
    ]

    prev_count = total
    for i, stage in enumerate(stages):
        name = stage.get("name", f"Stage {i + 1}")
        count = stage.get("count", 0)
        step_rate = (count / prev_count * 100) if prev_count else 0
        cum_rate = (count / total * 100) if total else 0
        lost = prev_count - count
        lost_rate = (lost / prev_count * 100) if prev_count else 0

        lines.append(
            f"| {name} | {count:,} | {step_rate:.1f}% | {cum_rate:.1f}% | {lost:,} | {lost_rate:.1f}% |"
        )
        prev_count = count

    overall = (stages[-1].get("count", 0) / total * 100) if total and stages else 0
    lines.extend(
        [
            "",
            f"**整体转化率:** {overall:.1f}%",
            "",
        ]
    )

    # Visual funnel
    lines.append("## 漏斗可视化")
    lines.append("")
    max_count = total
    for i, stage in enumerate(stages):
        name = stage.get("name", f"Stage {i + 1}")
        count = stage.get("count", 0)
        bar_len = int(count / max_count * 30) if max_count else 0
        bar = "█" * bar_len
        lines.append(f"  {name:15s} |{bar:<30s}| {count:,}")

    # Find biggest drop-off
    max_drop = 0
    max_drop_stage = ""
    for i in range(1, len(stages)):
        drop = stages[i - 1].get("count", 0) - stages[i].get("count", 0)
        if drop > max_drop:
            max_drop = drop
            max_drop_stage = stages[i].get("name", f"Stage {i + 1}")

    if max_drop_stage:
        lines.extend(["", f"⚠️ **最大流失环节:** {max_drop_stage} (流失 {max_drop:,})"])

    return "\n".join(lines)


def _campaign_roi(args: dict) -> str:
    """Campaign ROI analysis."""
    campaigns = args.get("campaigns", [])
    if not campaigns:
        return "❌ campaigns is required. Provide as list of {name, cost, revenue, conversions}."

    lines = [
        "# 营销活动 ROI 分析",
        "",
        "| 活动 | 投入 | 收入 | 利润 | ROI | ROAS | 转化数 | CPA |",
        "|------|------|------|------|-----|------|--------|-----|",
    ]

    total_cost = 0
    total_revenue = 0
    total_conv = 0

    for camp in campaigns:
        name = camp.get("name", "Unknown")
        cost = float(camp.get("cost", 0))
        revenue = float(camp.get("revenue", 0))
        conversions = int(camp.get("conversions", 0))
        profit = revenue - cost
        roi = (profit / cost * 100) if cost else 0
        roas = (revenue / cost) if cost else 0
        cpa = (cost / conversions) if conversions else 0

        total_cost += cost
        total_revenue += revenue
        total_conv += conversions

        lines.append(
            f"| {name} | ¥{cost:,.0f} | ¥{revenue:,.0f} | ¥{profit:,.0f} | {roi:+.1f}% | {roas:.2f}x | {conversions} | ¥{cpa:.0f} |"
        )

    # Totals
    total_profit = total_revenue - total_cost
    total_roi = (total_profit / total_cost * 100) if total_cost else 0
    total_roas = (total_revenue / total_cost) if total_cost else 0
    total_cpa = (total_cost / total_conv) if total_conv else 0

    lines.append(
        f"| **合计** | **¥{total_cost:,.0f}** | **¥{total_revenue:,.0f}** | **¥{total_profit:,.0f}** | **{total_roi:+.1f}%** | **{total_roas:.2f}x** | **{total_conv}** | **¥{total_cpa:.0f}** |"
    )
    lines.append("")

    # Performance ranking
    ranked = sorted(
        campaigns,
        key=lambda c: float(c.get("revenue", 0)) / max(float(c.get("cost", 1)), 1),
        reverse=True,
    )
    lines.extend(["## 活动排名 (按ROAS)", ""])
    for i, camp in enumerate(ranked, 1):
        cost = float(camp.get("cost", 0))
        revenue = float(camp.get("revenue", 0))
        roas = revenue / cost if cost else 0
        icon = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else f"  {i}."
        lines.append(f"{icon} {camp.get('name', '?')} — ROAS: {roas:.2f}x")

    lines.extend(
        [
            "",
            "## 优化建议",
            f"- 总体ROAS: {total_roas:.2f}x {'✅ 盈利' if total_roas > 1 else '❌ 亏损'}",
            f"- 单次转化成本(CPA): ¥{total_cpa:.0f}",
            f"- 最高效活动: {ranked[0].get('name', '?') if ranked else 'N/A'}",
            "- 建议增加高效活动预算，暂停低ROAS活动",
        ]
    )
    return "\n".join(lines)


def _channel_analysis(args: dict) -> str:
    """Sales channel attribution analysis."""
    file_path = args.get("file_path", "")
    channel_col = args.get("channel_col", "channel")
    amount_col = args.get("amount_col", "amount")

    if not file_path:
        return "❌ file_path is required for channel analysis."

    data = _load_data(file_path)
    if not data:
        return "❌ Could not load data."

    channels: dict[str, dict[str, float]] = {}
    for row in data:
        ch = row.get(channel_col, "Unknown")
        if ch not in channels:
            channels[ch] = {"revenue": 0, "count": 0}
        try:
            channels[ch]["revenue"] += float(row.get(amount_col, "0").replace(",", ""))
        except (ValueError, TypeError):
            pass
        channels[ch]["count"] += 1

    total_rev = sum(c["revenue"] for c in channels.values())
    total_count = sum(c["count"] for c in channels.values())

    lines = [
        "# 渠道分析",
        "",
        f"**总销售额:** ¥{total_rev:,.0f} | **总订单数:** {total_count}",
        "",
        "| 渠道 | 销售额 | 占比 | 订单数 | 客单价 |",
        "|------|--------|------|--------|--------|",
    ]

    for ch, info in sorted(channels.items(), key=lambda x: -x[1]["revenue"]):
        rev = info["revenue"]
        pct = rev / total_rev * 100 if total_rev else 0
        count = info["count"]
        aov = rev / count if count else 0
        lines.append(f"| {ch} | ¥{rev:,.0f} | {pct:.1f}% | {count} | ¥{aov:.0f} |")

    # Visualization
    lines.extend(["", "## 渠道占比可视化", ""])
    for ch, info in sorted(channels.items(), key=lambda x: -x[1]["revenue"]):
        pct = info["revenue"] / total_rev * 100 if total_rev else 0
        bar_len = int(pct / 100 * 40)
        bar = "█" * bar_len
        lines.append(f"  {ch:15s} |{bar:<40s}| {pct:.1f}%")

    return "\n".join(lines)


def _trend_analysis(args: dict) -> str:
    """Sales trend analysis over time."""
    file_path = args.get("file_path", "")
    date_col = args.get("date_col", "date")
    amount_col = args.get("amount_col", "amount")

    if not file_path:
        return "❌ file_path is required for trend analysis."

    data = _load_data(file_path)
    if not data:
        return "❌ Could not load data."

    # Aggregate by month
    monthly: dict[str, float] = {}
    for row in data:
        date_val = row.get(date_col, "")
        if len(date_val) >= 7:
            month = date_val[:7]  # YYYY-MM
        else:
            continue
        try:
            monthly[month] = monthly.get(month, 0) + float(
                row.get(amount_col, "0").replace(",", "")
            )
        except (ValueError, TypeError):
            pass

    if not monthly:
        return "❌ No valid monthly data found."

    sorted_months = sorted(monthly.keys())
    values = [monthly[m] for m in sorted_months]

    # Calculate trend
    if len(values) >= 2:
        first_half_avg = (
            statistics.mean(values[: len(values) // 2]) if values[: len(values) // 2] else 0
        )
        second_half_avg = (
            statistics.mean(values[len(values) // 2 :]) if values[len(values) // 2 :] else 0
        )
        growth = (
            ((second_half_avg - first_half_avg) / first_half_avg * 100) if first_half_avg else 0
        )
        trend = "📈 上升" if growth > 5 else "📉 下降" if growth < -5 else "➡️ 平稳"
    else:
        growth = 0
        trend = "数据不足"

    # MoM growth
    lines = [
        "# 销售趋势分析",
        "",
        f"**时间范围:** {sorted_months[0]} ~ {sorted_months[-1]}",
        f"**趋势:** {trend} ({growth:+.1f}%)",
        "",
        "## 月度销售数据",
        "",
        "| 月份 | 销售额 | 环比增长 | 趋势图 |",
        "|------|--------|---------|--------|",
    ]

    max_val = max(values) if values else 1
    prev_val = None
    for month in sorted_months:
        val = monthly[month]
        mom = ((val - prev_val) / prev_val * 100) if prev_val else 0
        mom_str = f"{mom:+.1f}%" if prev_val is not None else "—"
        bar_len = int(val / max_val * 30) if max_val else 0
        bar = "█" * bar_len
        lines.append(f"| {month} | ¥{val:,.0f} | {mom_str} | `{bar}` |")

    lines.extend(
        [
            "",
            "## 统计摘要",
            f"- **月均销售额:** ¥{statistics.mean(values):,.0f}",
            f"- **最高月:** {sorted_months[values.index(max(values))]} (¥{max(values):,.0f})",
            f"- **最低月:** {sorted_months[values.index(min(values))]} (¥{min(values):,.0f})",
        ]
    )

    if len(values) > 1:
        lines.append(f"- **标准差:** ¥{statistics.stdev(values):,.0f}")
        lines.append(
            f"- **变异系数:** {statistics.stdev(values) / statistics.mean(values) * 100:.1f}%"
            if statistics.mean(values)
            else ""
        )

    return "\n".join(lines)


def _marketing_summary(args: dict) -> str:
    """Generate a marketing summary dashboard."""
    file_path = args.get("file_path", "")
    if not file_path:
        return "❌ file_path is required."

    data = _load_data(file_path)
    if not data:
        return "❌ Could not load data."

    amount_col = args.get("amount_col", "amount")
    date_col = args.get("date_col", "date")
    channel_col = args.get("channel_col", "channel")

    total_revenue = 0
    total_orders = len(data)
    channels: set[str] = set()
    dates: list[str] = []

    for row in data:
        try:
            total_revenue += float(row.get(amount_col, "0").replace(",", ""))
        except (ValueError, TypeError):
            pass
        ch = row.get(channel_col, "")
        if ch:
            channels.add(ch)
        d = row.get(date_col, "")
        if d:
            dates.append(d)

    aov = total_revenue / total_orders if total_orders else 0
    date_range = f"{min(dates)} ~ {max(dates)}" if dates else "N/A"

    lines = [
        "# 营销数据总览",
        "",
        "| 指标 | 数值 |",
        "|------|------|",
        f"| 总销售额 | ¥{total_revenue:,.0f} |",
        f"| 总订单数 | {total_orders:,} |",
        f"| 客单价 | ¥{aov:.0f} |",
        f"| 活跃渠道数 | {len(channels)} |",
        f"| 数据时间范围 | {date_range} |",
        "",
        "### 渠道列表",
        "",
    ]
    for ch in sorted(channels):
        lines.append(f"- {ch}")

    lines.extend(
        [
            "",
            "💡 使用 `action=rfm` 查看客户分群, `action=channel` 查看渠道详情, `action=trend` 查看趋势分析",
        ]
    )
    return "\n".join(lines)


# ── Utility functions ──────────────────────────────────────────


def _score_quartiles(items: list[tuple[str, float]], reverse: bool = False) -> dict[str, int]:
    """Score items 1-5 based on quartiles."""
    if not items:
        return {}
    sorted_items = sorted(items, key=lambda x: x[1], reverse=reverse)
    n = len(sorted_items)
    scores: dict[str, int] = {}
    for i, (key, _) in enumerate(sorted_items):
        percentile = (i / n) * 100
        if percentile < 20:
            scores[key] = 1
        elif percentile < 40:
            scores[key] = 2
        elif percentile < 60:
            scores[key] = 3
        elif percentile < 80:
            scores[key] = 4
        else:
            scores[key] = 5
    return scores


def _rfm_segment(r: int, f: int, m: int) -> str:
    """Classify customer into RFM segment."""
    if r >= 4 and f >= 4 and m >= 4:
        return "Champions"
    if r >= 3 and f >= 3 and m >= 3:
        return "Loyal"
    if r >= 4 and f >= 2:
        return "Potential Loyalist"
    if r >= 4 and f == 1:
        return "New Customers"
    if r >= 3 and f <= 2:
        return "Promising"
    if r >= 2 and f >= 2 and m >= 2:
        return "Need Attention"
    if r == 2 and f <= 2:
        return "About to Sleep"
    if r <= 2 and f >= 3 and m >= 3:
        return "At Risk"
    if r == 1 and f >= 4 and m >= 4:
        return "Can't Lose Them"
    if r <= 2 and f <= 2 and m <= 2:
        return "Hibernating"
    return "Lost"


def _date_diff_days(date1: str, date2: str) -> int:
    """Calculate days between two date strings."""
    from datetime import datetime as dt

    try:
        d1 = dt.strptime(date1[:10], "%Y-%m-%d")
        d2 = dt.strptime(date2[:10], "%Y-%m-%d")
        return abs((d2 - d1).days)
    except (ValueError, TypeError):
        return 0
