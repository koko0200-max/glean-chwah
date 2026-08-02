"""Assembler: turn raw operator/validator outputs into validated Insights (P3.2)."""

from __future__ import annotations

import uuid
from typing import Any

from .contract import Claim, Evidence, Insight, Recommendation


def assemble_from_diagnosis(
    diagnosis: dict[str, Any],
    title: str = "异常诊断",
    method: str = "anomaly.diagnose",
) -> Insight:
    """Build an :class:`Insight` from :meth:`AnomalyDetector.diagnose` output."""
    findings = diagnosis.get("findings", {})
    validation = diagnosis.get("validation", {})
    consensus = diagnosis.get("consensus", [])

    methods = list(findings.keys())
    n_flagged = sum(len(v) for v in findings.values())
    score = float(validation.get("score", 0.0))
    verdict = validation.get("verdict", "review")

    evidence = [
        Evidence(
            source=m,
            description=f"{m} 标记 {len(v)} 个异常点",
            value=float(len(v)),
            detail={"sample": v[:3]},
        )
        for m, v in findings.items()
    ]
    if consensus:
        evidence.append(
            Evidence(
                source="ensemble_vote",
                description=f"多方法共识标记 {len(consensus)} 个点",
                value=float(len(consensus)),
            )
        )

    if n_flagged == 0:
        severity = "info"
        score = min(score, 0.3)
    else:
        severity = (
            "high" if score >= 0.7 and verdict == "pass" else "medium" if score >= 0.4 else "low"
        )
    claim_text = (
        f"检测到 {n_flagged} 个异常候选（方法: {', '.join(methods)}），"
        f"共识 {len(consensus)} 个，验证结论: {verdict}。"
    )
    recs = [
        Recommendation(
            action="对共识异常点做业务复核" if n_flagged else "维持现有监控，无需干预",
            rationale=f"交叉验证得分 {score:.0%}",
            priority=1 if (verdict == "pass" and n_flagged) else 3,
        )
    ]
    return Insight(
        id=str(uuid.uuid4())[:8],
        title=title,
        method=method,
        claim=Claim(text=claim_text, confidence=score, severity=severity),
        evidence=evidence,
        recommendations=recs,
        meta={"verdict": verdict, "n_flagged": n_flagged},
    )


def assemble_from_contribution(
    op_result: dict[str, Any],
    title: str = "贡献度分解",
    method: str = "operators.contribution",
) -> Insight:
    """Build an :class:`Insight` from a ``contribution`` operator result dict."""
    findings = op_result.get("findings", [])
    total = op_result.get("metrics", {}).get("total_delta", 0.0)
    top = findings[0] if findings else None
    evidence = [
        Evidence(
            source="contribution",
            description=f"维度 {f['dim']} 贡献 {f['contribution']:.1%}（Δ={f['delta']:.2f}）",
            value=float(f["contribution"]),
        )
        for f in findings[:5]
    ]
    top_text = (
        f"维度 {top['dim']} 是主要驱动（贡献 {top['contribution']:.1%}）" if top else "无显著变化"
    )
    return Insight(
        id=str(uuid.uuid4())[:8],
        title=title,
        method=method,
        claim=Claim(
            text=f"总变化 {total:.2f}，{top_text}",
            confidence=0.8,
            severity="medium",
        ),
        evidence=evidence,
        recommendations=[
            Recommendation(action="聚焦最大贡献维度做根因下钻", rationale="贡献度最高", priority=2)
        ],
        meta={"total_delta": total},
    )
