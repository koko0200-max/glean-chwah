"""Playbooks: declarative, shareable analytical recipes (P3.1).

A :class:`Playbook` is an ordered set of :class:`PlaybookStep` actions — run an
operator, validate a gate, or emit a report.  Playbooks are serialised as YAML
so analysts can author and version them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import yaml


@dataclass
class PlaybookStep:
    id: str
    action: str  # "run_operator" | "validate" | "report"
    target: str  # operator name / validator name / "consensus"
    params: dict[str, Any] = field(default_factory=dict)
    depends_on: list[str] = field(default_factory=list)
    gate: str | None = None  # if set, require this validation verdict != REJECT

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "action": self.action,
            "target": self.target,
            "params": self.params,
            "depends_on": self.depends_on,
            "gate": self.gate,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> PlaybookStep:
        return cls(
            id=d["id"],
            action=d["action"],
            target=d["target"],
            params=d.get("params", {}),
            depends_on=d.get("depends_on", []),
            gate=d.get("gate"),
        )


@dataclass
class Playbook:
    id: str
    name: str
    trigger: str  # keyword/signal that selects this playbook
    description: str = ""
    steps: list[PlaybookStep] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "trigger": self.trigger,
            "description": self.description,
            "steps": [s.to_dict() for s in self.steps],
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Playbook:
        return cls(
            id=d["id"],
            name=d["name"],
            trigger=d["trigger"],
            description=d.get("description", ""),
            steps=[PlaybookStep.from_dict(s) for s in d.get("steps", [])],
        )

    # ── YAML serialisation ──
    def to_yaml(self) -> str:
        return yaml.safe_dump(self.to_dict(), sort_keys=False, allow_unicode=True)

    @classmethod
    def from_yaml(cls, text: str) -> Playbook:
        return cls.from_dict(yaml.safe_load(text))

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(self.to_yaml())

    @classmethod
    def load(cls, path: str) -> Playbook:
        with open(path, encoding="utf-8") as fh:
            return cls.from_yaml(fh.read())


# ── Built-in playbooks ────────────────────────────────────────────────────────

DEFAULT_PLAYBOOKS: list[Playbook] = [
    Playbook(
        id="pb_diagnose_anomaly",
        name="异常诊断",
        trigger="anomaly|异常|突变|离群",
        description="多方法异常检测 + 交叉验证 + 共识投票",
        steps=[
            PlaybookStep("s1", "run_operator", "threshold_rule", {"mode": "above", "k": 3.0}),
            PlaybookStep("s2", "run_operator", "sh_esd", {"period": 12}, depends_on=["s1"]),
            PlaybookStep("s3", "run_operator", "ensemble_vote", {}, depends_on=["s1", "s2"]),
            PlaybookStep(
                "s4", "validate", "cross_check", {}, depends_on=["s3"], gate="cross_check"
            ),
            PlaybookStep("s5", "report", "consensus", {}, depends_on=["s4"]),
        ],
    ),
    Playbook(
        id="pb_root_cause",
        name="根因定位",
        trigger="root_cause|根因|归因|因素分解",
        description="对指标变化做贡献度 / LMDI / Adtributor 分解",
        steps=[
            PlaybookStep("r1", "run_operator", "contribution", {}),
            PlaybookStep("r2", "run_operator", "lmdi", {}, depends_on=["r1"]),
            PlaybookStep("r3", "run_operator", "adtributor", {}, depends_on=["r1"]),
            PlaybookStep(
                "r4", "validate", "cross_check", {}, depends_on=["r2", "r3"], gate="cross_check"
            ),
            PlaybookStep("r5", "report", "top_cause", {}, depends_on=["r4"]),
        ],
    ),
    Playbook(
        id="pb_forecast_review",
        name="预测复核",
        trigger="forecast|预测|回测|趋势",
        description="回测择优 + STL 分解 + 基准对比",
        steps=[
            PlaybookStep("f1", "run_operator", "backtest_selector", {"metric": "mape"}),
            PlaybookStep("f2", "run_operator", "stl", {"period": 12}, depends_on=["f1"]),
            PlaybookStep(
                "f3", "validate", "baseline_lift", {}, depends_on=["f1"], gate="baseline_lift"
            ),
            PlaybookStep("f4", "report", "forecast", {}, depends_on=["f3"]),
        ],
    ),
]
