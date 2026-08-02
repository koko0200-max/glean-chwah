"""PlanGate — Request-Validate-Commit 的规划校验门（借鉴 DataFlow-Harness）.

## 移植来源与动机

DataFlow-Harness（北京大学等，arXiv:2607.16617）提出 **NL2Pipeline gap**：
自然语言已能变成代码，却还没变成「平台原生、可保存可编辑的 Pipeline（DAG）」。
论文的核心不是给模型更多工具，而是给环境三样东西：

1. **MCP** —— 让模型看见平台现有算子与当前流程状态；
2. **Skills** —— 补上接口文档没写的「操作顺序知识」（先做哪步、后做哪步）；
3. **Request-Validate-Commit** —— 每次修改先校验（DAG 不能绕回上游成环、
   上一个节点的输出字段要能交给下一个节点），通过才提交。

论文 Table 1：同一模型，MCP-only 通过率 83.3%，完整 Harness（加 Skills +
受限修改 + 系统校验）93.3%。差值主要来自「操作顺序」。

本模块把这套「先校验后提交」的不变量复刻到 glean-chwah 的多步规划上，
作为**架构**与**思维逻辑**的共用支柱：

- ``PlanGate`` 负责「Validate」：DAG 无环 + 依赖存在 + 步骤间端口/类型兼容；
  任何 plan 进入「Commit」（执行）前必须先过这一关，否则退回。
- ``ProceduralSkills`` 负责「Skills」：把「先做哪步后做哪步」的已知良好顺序
  沉淀为可复用知识，用于给 plan 排序、或提示顺序冲突。

纯标准库、零 LLM 依赖，可独立导入与测试；``SpeculativePlanner`` 已接入。
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any

# ── 校验结果模型 ────────────────────────────────────────────────────────────


@dataclass
class ValidationIssue:
    """单条校验问题。severity=error 阻断提交，warning 仅提示。"""

    severity: str  # "error" | "warning"
    code: str  # CYCLE / MISSING_DEP / SELF_DEP / PORT_MISMATCH ...
    message: str
    step_ids: list[Any] = field(default_factory=list)


@dataclass
class ValidationReport:
    """plan 的校验报告。"""

    issues: list[ValidationIssue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """无 error 级问题才允许提交（对应 Request-Validate-Commit 的 Commit）。"""
        return not any(i.severity == "error" for i in self.issues)

    @property
    def errors(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == "warning"]

    def __str__(self) -> str:
        if not self.issues:
            return "OK (no issues)"
        return "; ".join(f"[{i.severity}] {i.code}: {i.message}" for i in self.issues)


@dataclass
class SkillRule:
    """程序性技能规则（DataFlow 的 Skills：操作顺序知识）。

    ``domain`` 标识领域（如 ``data-analysis``）；``before``/``after`` 为顺序
    关键词（出现在步骤的 action/target 文本中即视为该步骤属于此序位）；
    ``reason`` 解释为何该顺序成立。对应文档 ``SkillRule(domain, before, after, reason)``。
    """

    domain: str
    before: str
    after: str
    reason: str = ""


# ── 步骤归一化（兼容 PlanStep 对象与裸 dict） ────────────────────────────────


def _norm(step: Any) -> dict:
    """把 step 对象/dict 统一为含标准字段的 dict。

    用 ``getattr`` 兜底，使 PlanGate 不强制依赖 ``SpeculativePlanner.PlanStep``
    的字段布局——这是思维逻辑层应有的「对上游宽松、对自身严格」。
    """
    if isinstance(step, dict):
        return step
    return {
        "step_id": getattr(step, "step_id", None),
        "depends_on": list(getattr(step, "depends_on", []) or []),
        "type": str(getattr(step, "type", "")),
        "target": getattr(step, "target", ""),
        "action": getattr(step, "action", ""),
        "produces": list(getattr(step, "produces", []) or []),
        "consumes": list(getattr(step, "consumes", []) or []),
    }


class PlanGate:
    """规划校验门：DAG 结构 + 端口兼容（DataFlow 的 Validate 环节）。"""

    # ── DAG 结构校验 ────────────────────────────────────────────────────────

    def validate_dag(self, steps: list[Any]) -> list[ValidationIssue]:
        """校验依赖图：依赖存在、无自环、无环路。"""
        ns: list[dict] = [_norm(s) for s in steps]
        id_to_idx = {s["step_id"]: i for i, s in enumerate(ns)}
        issues: list[ValidationIssue] = []

        for s in ns:
            sid = s["step_id"]
            for d in s["depends_on"]:
                if d not in id_to_idx:
                    issues.append(
                        ValidationIssue(
                            "error",
                            "MISSING_DEP",
                            f"step {sid!r} depends on unknown step {d!r}",
                            [sid],
                        )
                    )
                elif d == sid:
                    issues.append(
                        ValidationIssue(
                            "error",
                            "SELF_DEP",
                            f"step {sid!r} depends on itself",
                            [sid],
                        )
                    )

        # 环路检测（DFS 三色标记）
        WHITE, GRAY, BLACK = 0, 1, 2
        color = {s["step_id"]: WHITE for s in ns}
        stack: list[Any] = []

        def dfs(u: Any) -> None:
            color[u] = GRAY
            stack.append(u)
            for d in ns[id_to_idx[u]]["depends_on"]:
                if d not in id_to_idx:
                    continue
                if color[d] == GRAY:
                    cycle = stack[stack.index(d) :] + [d]
                    issues.append(
                        ValidationIssue(
                            "error",
                            "CYCLE",
                            "dependency cycle: " + " -> ".join(repr(c) for c in cycle),
                            list(cycle),
                        )
                    )
                elif color[d] == WHITE:
                    dfs(d)
            color[u] = BLACK
            stack.pop()

        for s in ns:
            if color[s["step_id"]] == WHITE:
                dfs(s["step_id"])

        return issues

    # ── 端口/类型兼容校验 ────────────────────────────────────────────────────

    def validate_ports(
        self,
        steps: list[Any],
        ports: dict[Any, dict] | None = None,
        port_types: dict[str, str] | None = None,
        strict: bool = False,
    ) -> list[ValidationIssue]:
        """校验步骤间「字段/产物」能否接上（对应 DataFlow 的字段兼容检查）。

        ``ports[step_id] = {"produces": [...], "consumes": [...]}``，也可直接把
        ``produces``/``consumes`` 挂在 step 对象上。一个 step 消费某产物时，
        要求它(或它的依赖)中有步骤产出该产物；无依赖却有人产出则放行
        （视为外部/共享数据，如读取数据库）。

        Parameters
        ----------
        port_types : dict | None
            端口类型注册表，键为 ``"step_id:port"``，值为类型名（如 ``"dataframe"``）。
            当生产者与消费者的同端口类型不一致时，报 ``TYPE_MISMATCH``（error）。
        strict : bool
            为 True 时，「消费了无人生产的产物」也从 warning 升级为 error
            （对应文档「消费的产物必须有生产者 error」）；默认 False 以保留
            外部/共享数据的放行语义。
        """
        ns: list[dict] = [_norm(s) for s in steps]
        issues: list[ValidationIssue] = []

        produced: dict[Any, set] = {}
        for s in ns:
            p = set(s.get("produces", []))
            if ports and s["step_id"] in ports:
                p |= set(ports[s["step_id"]].get("produces", []))
            produced[s["step_id"]] = p
        set().union(*produced.values()) if produced else set()

        for s in ns:
            consumes = set(s.get("consumes", []))
            if ports and s["step_id"] in ports:
                consumes |= set(ports[s["step_id"]].get("consumes", []))
            for c in consumes:
                deps = set(s["depends_on"])
                if not deps:
                    producer_id = next((sid for sid, pr in produced.items() if c in pr), None)
                    satisfied = producer_id is not None
                else:
                    producer_id = next((d for d in deps if c in produced.get(d, set())), None)
                    satisfied = producer_id is not None
                if not satisfied:
                    issues.append(
                        ValidationIssue(
                            "error" if strict else "warning",
                            "PORT_MISMATCH",
                            f"step {s['step_id']!r} consumes {c!r} but no dependency produces it",
                            [s["step_id"]],
                        )
                    )
                elif port_types is not None and producer_id is not None:
                    prod_type = port_types.get(f"{producer_id}:{c}")
                    cons_type = port_types.get(f"{s['step_id']}:{c}")
                    if prod_type is not None and cons_type is not None and prod_type != cons_type:
                        issues.append(
                            ValidationIssue(
                                "error",
                                "TYPE_MISMATCH",
                                f"step {s['step_id']!r} expects {c!r} of type "
                                f"{cons_type!r} but step {producer_id!r} produces "
                                f"type {prod_type!r}",
                                [s["step_id"], producer_id],
                            )
                        )
        return issues

    # ── 聚合 ────────────────────────────────────────────────────────────────

    def validate(
        self,
        steps: list[Any],
        ports: dict[Any, dict] | None = None,
        port_types: dict[str, str] | None = None,
        strict: bool = False,
    ) -> ValidationReport:
        """Validate 环节入口：结构 + 端口，汇成报告。"""
        issues = self.validate_dag(steps) + self.validate_ports(steps, ports, port_types, strict)
        return ValidationReport(issues)


# ── 程序性技能（DataFlow 的 Skills：操作顺序知识） ───────────────────────────


class ProceduralSkills:
    """「先做哪步后做哪步」的已知良好顺序知识库。

    对应 DataFlow-Harness 的 Skills：接口文档说不清操作顺序时，这类知识把
    通过率从 83.3% 拉到 93.3%。注意论文也指出「Skill 写得越死反而可能堵路」
    （如评论治理 10/10→9/10），所以本类只**建议**不**强制**，冲突以 warning 提示。

    规则以 ``SkillRule(domain, before, after, reason)`` 存储；``register`` 兼容
    旧接口，把顺序列表展开为相邻关键词对规则。``suggest_order`` 在规则诱导的
    偏序上做**拓扑安全**重排（有环则回退原顺序，永不输出环）。
    """

    def __init__(self) -> None:
        self._procs: dict[str, list[str]] = {}
        self._rule_index: dict[str, list[SkillRule]] = {}

    def register(self, name: str, order: list[str]) -> None:
        """登记一条程序性知识（兼容旧接口）。

        ``order`` 为规范化顺序关键词；相邻关键词对自动展开为 ``SkillRule``。
        """
        self._procs[name] = [o.lower() for o in order]
        rules = self._rule_index.setdefault(name, [])
        for a, b in zip(order, order[1:], strict=False):
            rules.append(
                SkillRule(name, a.lower(), b.lower(), reason=f"procedure {name}: {a} before {b}")
            )

    def add_rule(self, domain: str, before: str, after: str, reason: str = "") -> None:
        """显式登记一条顺序规则（文档 ``SkillRule(domain, before, after, reason)``）。

        适用于不便用线性顺序列表表达的多领域/非传递顺序知识。
        """
        self._rule_index.setdefault(domain, []).append(
            SkillRule(domain, before.lower(), after.lower(), reason)
        )

    def _match_proc(self, steps: list[dict]) -> list[str] | None:
        """按步骤文本自动挑选最贴合的顺序列表。"""
        blob = " ".join(f"{s.get('action', '')} {s.get('target', '')}".lower() for s in steps)
        for _pname, porder in self._procs.items():
            if any(kw in blob for kw in porder):
                return porder
        return None

    def _matched_domain(self, steps: list[dict], procedure: str | None = None) -> str | None:
        """返回最贴合的步骤领域名（用于取顺序列表 / 规则）。"""
        if procedure and (procedure in self._procs or procedure in self._rule_index):
            return procedure
        blob = " ".join(f"{s.get('action', '')} {s.get('target', '')}".lower() for s in steps)
        for pname, porder in self._procs.items():
            if any(kw in blob for kw in porder):
                return pname
        for dname, rules in self._rule_index.items():
            kws = {r.before for r in rules} | {r.after for r in rules}
            if any(kw in blob for kw in kws):
                return dname
        return None

    @staticmethod
    def _step_rank(step: dict, order: list[str]) -> int:
        text = (step.get("action", "") + " " + step.get("target", "")).lower()
        for idx, kw in enumerate(order):
            if kw in text:
                return idx
        return len(order)

    def advise(
        self, steps: list[Any], procedure: str | None = None
    ) -> tuple[list[dict], list[str]]:
        """给出顺序建议：返回(重排后的步骤, 提示 notes)。

        不修改输入；冲突仅产生 warning 级 note，符合「Skill 不能写死」的论文结论。
        重排经 ``suggest_order``（拓扑安全），保证建议不会引入新环。
        """
        ns: list[dict] = [_norm(s) for s in steps]
        order = (self._procs.get(procedure) if procedure else None) or self._match_proc(ns)
        if not order:
            return ns, ["no matching procedure; order unchanged"]

        ordered = self.suggest_order(ns, procedure)
        notes: list[str] = []
        for new_i, s in enumerate(ordered):
            r = self._step_rank(s, order)
            if r < len(order) and r != new_i:
                notes.append(
                    f"order hint: '{s['action']}' fits position {r} but currently at {new_i}"
                )
        return ordered, notes

    def suggest_order(self, steps: list[Any], procedure: str | None = None) -> list[dict]:
        """拓扑安全的顺序重排（文档 ``suggest_order``）。

        按命中领域的顺序列表 / ``SkillRule`` 构建 before→after 偏序，做稳定拓扑
        排序；若规则间存在环（防御性处理），则**回退到原顺序**——永不输出环，
        保证「建议」不会把走得通的路堵死（呼应论文结论）。
        """
        ns: list[dict] = [_norm(s) for s in steps]
        domain = self._matched_domain(ns, procedure)
        if not domain:
            return ns
        order = self._procs.get(domain) or []
        rules = self._rule_index.get(domain, [])
        keywords = set(order) | {r.before for r in rules} | {r.after for r in rules}
        by_kw = self._build_keyword_index(ns, keywords)
        edges = self._build_order_edges(order, by_kw)
        edges.extend(self._build_rule_edges(rules, by_kw))
        return self._topo_stable(ns, edges)

    @staticmethod
    def _build_keyword_index(ns: list[dict], keywords: set[str]) -> dict[str, list[int]]:
        by_kw: dict[str, list[int]] = {}
        for i, s in enumerate(ns):
            text = (s.get("action", "") + " " + s.get("target", "")).lower()
            for kw in keywords:
                if kw and kw in text:
                    by_kw.setdefault(kw, []).append(i)
        return by_kw

    @staticmethod
    def _build_order_edges(order: list[str], by_kw: dict[str, list[int]]) -> list[tuple[int, int]]:
        edges: list[tuple[int, int]] = []
        for a_i, a in enumerate(order):
            for b in order[a_i + 1 :]:
                for bi in by_kw.get(a, []):
                    for ai in by_kw.get(b, []):
                        if bi != ai:
                            edges.append((bi, ai))
        return edges

    @staticmethod
    def _build_rule_edges(
        rules: list[SkillRule], by_kw: dict[str, list[int]]
    ) -> list[tuple[int, int]]:
        edges: list[tuple[int, int]] = []
        for r in rules:
            for bi in by_kw.get(r.before, []):
                for ai in by_kw.get(r.after, []):
                    if bi != ai:
                        edges.append((bi, ai))
        return edges

    @staticmethod
    def _topo_stable(ns: list[dict], edges: list[tuple[int, int]]) -> list[dict]:
        """Kahn 稳定拓扑排序；有环则回退原顺序。"""
        n = len(ns)
        if not edges:
            return ns
        indeg = [0] * n
        adj: list[list[int]] = [[] for _ in range(n)]
        for u, v in edges:
            if 0 <= u < n and 0 <= v < n and u != v:
                adj[u].append(v)
                indeg[v] += 1
        q = deque(i for i in range(n) if indeg[i] == 0)
        order: list[int] = []
        while q:
            u = q.popleft()
            order.append(u)
            for v in adj[u]:
                indeg[v] -= 1
                if indeg[v] == 0:
                    q.append(v)
        if len(order) != n:  # 有环 → 回退
            return ns
        return [ns[i] for i in order]
