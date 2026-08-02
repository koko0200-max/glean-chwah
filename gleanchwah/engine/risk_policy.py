"""RiskPolicy — 四档风险分级审批引擎。

为什么需要它
------------
自主 Agent 的致命风险不是「做错事」，而是「在没任何人确认的情况下做了不可逆的事」：
``rm -rf``、改 ``.env``、``sudo``、删除含密钥的文件……这些动作一旦自动执行，代价极高。

OpenCursor 与 Maka Agent 两篇独立文章都收敛到同一设计：把每个动作按风险分成四档，
由**策略引擎**而非散落的 if-else 决定「放行 / 询问 / 审查 / 禁止」。本文档把这一共识
落地为 GleanChwah 的通用审批层，与 ``feedback_guard.FeedbackCircuitBreaker``（运行时熔断）
正交——后者管「反馈回灌是否健康」，本模块管「执行动作是否被允许」。

四档（数值越大越严）：
    ALLOW  (0)  自动放行，无副作用或已白名单
    ASK    (1)  需要用户/调用方确认一次（如删除自己的临时文件）
    REVIEW (2)  需要人工审查后放行（如修改生产配置）
    DENY   (3)  直接拒绝（如 ``rm -rf /``、读取密钥文件）

用法::

    policy = RiskPolicy.default()
    decision = policy.evaluate("rm -rf /data")
    if decision.level >= RiskLevel.REVIEW:
        approved = await approval_fn(decision)   # 交给人或 HITL
    if decision.allowed and approved:
        ... 执行 ...
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import IntEnum


class RiskLevel(IntEnum):
    """风险等级，数值越大越严格。"""

    ALLOW = 0
    ASK = 1
    REVIEW = 2
    DENY = 3

    @property
    def label(self) -> str:
        return self.name


@dataclass
class RiskRule:
    """一条风险规则：当 ``pattern`` 命中 ``target`` 文本时，施加对应等级。"""

    id: str
    pattern: str
    level: RiskLevel
    description: str = ""
    scope: str = "generic"  # shell | file | network | data ...
    # 命中的动作类别，用于上层做差异化处理（如 REVIEW 走工单、ASK 走弹窗）
    category: str = "generic"

    _compiled: re.Pattern[str] | None = field(default=None, repr=False, compare=False)

    def matches(self, target: str) -> bool:
        if self._compiled is None:
            self._compiled = re.compile(self.pattern, re.IGNORECASE)
        return bool(self._compiled.search(target))

    def compiled(self) -> re.Pattern[str]:
        if self._compiled is None:
            self._compiled = re.compile(self.pattern, re.IGNORECASE)
        return self._compiled


@dataclass
class RiskDecision:
    """策略评估结论。"""

    level: RiskLevel
    target: str
    reasons: list[str] = field(default_factory=list)
    matched_rules: list[str] = field(default_factory=list)

    @property
    def allowed(self) -> bool:
        """默认情况下 DENY 才是硬阻止；ASK/REVIEW 需调用方二次确认后才算最终放行。"""
        return self.level != RiskLevel.DENY

    @property
    def requires_approval(self) -> bool:
        return self.level in (RiskLevel.ASK, RiskLevel.REVIEW)

    def explain(self) -> str:
        return "; ".join(self.reasons) or f"level={self.level.label}"


# ── 默认规则集 ──────────────────────────────────────────────────────────────
# 覆盖文章 2/5 反复出现的高危动作。规则按「从严」原则：匹配到的最高等级生效。
# 注意：这些正则是**语义信号**级别的，真正的执行前门禁仍由 sandbox.ASTGate 做 AST 校验。

_DEFAULT_RULES: list[RiskRule] = [
    RiskRule(
        id="shell-destructive-recursive",
        pattern=r"\brm\s+(-rf|-fr|--recursive)\b|\brm\s+-r\s+-f\b|\brmdir\s+/[sS]",
        level=RiskLevel.DENY,
        scope="shell",
        category="filesystem",
        description="递归强制删除（rm -rf / rmdir 根路径）",
    ),
    RiskRule(
        id="shell-format-disk",
        pattern=r"\bmkfs\b|\bdd\b\s+.*\bof=/dev/|\bformat\s+[a-zA-Z]:",
        level=RiskLevel.DENY,
        scope="shell",
        category="filesystem",
        description="格式化磁盘 / 写原始设备",
    ),
    RiskRule(
        id="secret-file-access",
        pattern=r"\b(\.env|id_rsa|id_ed25519|credentials|token|secret)\b",
        level=RiskLevel.REVIEW,
        scope="file",
        category="secret",
        description="读取/操作密钥相关文件",
    ),
    RiskRule(
        id="privilege-escalation",
        pattern=r"\bsudo\b|\bpkexec\b",
        level=RiskLevel.REVIEW,
        scope="shell",
        category="privilege",
        description="提权操作（sudo / pkexec）",
    ),
    RiskRule(
        id="file-delete",
        pattern=r"\b(os\.remove|os\.unlink|os\.rmdir|shutil\.rmtree|pathlib\.Path.*\.unlink|pathlib\.Path.*\.rmdir|rm\s+-[^r])\b",
        level=RiskLevel.ASK,
        scope="file",
        category="filesystem",
        description="删除文件/目录（非递归强制）",
    ),
    RiskRule(
        id="network-egress",
        pattern=r"\b(requests\.(get|post)|httpx|urllib|curl|wget|socket\.create_connection)\b",
        level=RiskLevel.ASK,
        scope="network",
        category="network",
        description="对外网络请求",
    ),
    RiskRule(
        id="subprocess-shell",
        pattern=r"\b(subprocess\.(Popen|run|call)|\bos\.system\b|os\.popen)\b",
        level=RiskLevel.ASK,
        scope="shell",
        category="execution",
        description="起子进程执行命令",
    ),
]


class RiskPolicy:
    """四档风险分级审批引擎。

    设计要点
    --------
    * 规则可叠加：``evaluate`` 取所有命中规则中的**最高等级**。
    * 规则可热插拔：``add_rule`` / ``remove_rule`` 支持运行期动态治理。
    * 与治理解耦：评估是纯函数，是否真放行由调用方（沙箱/编排器）结合
      ``approval_fn`` 决定，本类不碰任何 IO。
    """

    def __init__(self, rules: list[RiskRule] | None = None) -> None:
        self.rules: list[RiskRule] = list(rules if rules is not None else _DEFAULT_RULES)
        self.on_deny: Callable[[RiskDecision], None] | None = None

    # -- 工厂 ---------------------------------------------------------------

    @classmethod
    def default(cls) -> RiskPolicy:
        """返回带默认规则集的策略实例。"""
        return cls([RiskRule(**vars(r)) for r in _DEFAULT_RULES])

    # -- 规则管理 -----------------------------------------------------------

    def add_rule(self, rule: RiskRule) -> None:
        self.rules.append(rule)

    def remove_rule(self, rule_id: str) -> bool:
        before = len(self.rules)
        self.rules = [r for r in self.rules if r.id != rule_id]
        return len(self.rules) != before

    def rules_for_scope(self, scope: str) -> list[RiskRule]:
        return [r for r in self.rules if r.scope == scope]

    # -- 评估 ---------------------------------------------------------------

    def evaluate(self, target: str, scope: str | None = None) -> RiskDecision:
        """对一段动作文本（命令/代码/SQL）做风险评级。

        Args:
            target: 待评估的文本（shell 命令、Python 代码片段、SQL 等）。
            scope:  可选，限定只在某个 scope 的规则里评估；为 ``None`` 时评估全部。

        Returns:
            ``RiskDecision``，``level`` 为命中的最高风险等级。
        """
        matched: list[RiskRule] = []
        for rule in self.rules:
            if scope is not None and rule.scope != scope:
                continue
            if rule.matches(target):
                matched.append(rule)

        if not matched:
            return RiskDecision(RiskLevel.ALLOW, target, ["无匹配规则，默认放行"])

        top = max(matched, key=lambda r: r.level.value)
        reasons = [f"[{r.level.label}] {r.id}: {r.description}" for r in matched]
        decision = RiskDecision(
            level=top.level,
            target=target,
            reasons=reasons,
            matched_rules=[r.id for r in matched],
        )
        if top.level == RiskLevel.DENY and self.on_deny is not None:
            try:
                self.on_deny(decision)
            except Exception as _exc:  # pragma: no cover - 告警回调不应影响主干
                pass
        return decision

    def is_safe(self, target: str, scope: str | None = None) -> bool:
        """便捷方法：是否可直接放行（ALLOW 或 ASK 且调用方愿自动确认）。"""
        return self.evaluate(target, scope).level == RiskLevel.ALLOW


__all__ = ["RiskLevel", "RiskRule", "RiskDecision", "RiskPolicy"]
