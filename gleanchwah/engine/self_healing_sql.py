"""SelfHealingSQL — SQL 生成的执行自修复闭环 + 词元级安全校验。

## 解决的两个问题

### 1. 缺少"执行 → 报错 → 修复"闭环

原 ``engine/sql_gen.py`` 已有 ``_validate``（静态）和 ``explain_check``
（语法预检），但缺最关键的一环：**SQL 语法正确 ≠ 语义正确**。
一次性生成的 Text-to-SQL 在真实业务库上准确率通常只有 50~70%；
带错误回灌重试 2~3 轮可以推到 85%+。

关键在于**回灌什么**。只喂 "no such column: 基地" 帮助有限；本模块会附上
从错误中定位到的相似列名候选（difflib 匹配），把"猜"变成"选"。

### 2. 危险关键字的子串误杀

原 ``_validate`` 用子串匹配整条 SQL，导致合法查询被误杀：

| SQL | 被误判为 | 原因 |
|---|---|---|
| ``SELECT created_at FROM t`` | CREATE | ``CREATED_AT`` 含 ``CREATE`` |
| ``SELECT updated_at FROM t`` | UPDATE | ``UPDATED_AT`` 含 ``UPDATE`` |
| ``SELECT deleted_flag FROM t`` | DELETE | ``DELETED_FLAG`` 含 ``DELETE`` |

``TokenValidator`` 用词元边界匹配修复，同时剥离注释/字符串防注入绕过。

用法::

    healer = SelfHealingSQL(llm_fn=my_llm)
    outcome = healer.run("各基地7月PE发货量排名", conn=conn, schema_text=schema)
    print(outcome.sql, outcome.rows, outcome.rounds)
"""

from __future__ import annotations

import difflib
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_DANGEROUS = (
    "DROP",
    "DELETE",
    "TRUNCATE",
    "ALTER",
    "CREATE",
    "INSERT",
    "UPDATE",
    "EXEC",
    "EXECUTE",
    "GRANT",
    "REVOKE",
    "ATTACH",
    "DETACH",
    "PRAGMA",
    "VACUUM",
    "REINDEX",
)

# 词元：字母数字下划线序列。词元级匹配确保 CREATED_AT 不会命中 CREATE。
_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

# 剥离字符串字面量与注释——否则 WHERE note='please DROP it' 误报，
# 而 SELECT 1 -- ; DROP TABLE t 又可能漏报。
_STRIP_RE = re.compile(
    r"'(?:[^']|'')*'"  # 单引号字符串（含 '' 转义）
    r'|"(?:[^"]|"")*"'  # 双引号标识符
    r"|--[^\n]*"  # 行注释
    r"|/\*.*?\*/",  # 块注释
    re.DOTALL,
)


# ── 词元级校验 ──────────────────────────────────────────────────────────────


@dataclass
class ValidationResult:
    ok: bool
    sql: str
    reason: str = ""
    statements: int = 1


class TokenValidator:
    """词元边界的 SQL 安全校验器，修复原实现的子串误杀。

    校验顺序（顺序本身就是防御纵深）：

    1. **剥离** 字符串与注释 —— 让后续判断只看真正的 SQL 结构；
    2. **多语句检测** —— 剥离后仍含 ``;`` 说明是堆叠注入；
    3. **首词元必须是 SELECT/WITH** —— 白名单优先于黑名单；
    4. **词元级黑名单** —— ``created_at`` 不再误伤。
    """

    def __init__(self, dangerous: tuple[str, ...] = DEFAULT_DANGEROUS) -> None:
        self.dangerous = {k.upper() for k in dangerous}

    def validate(self, sql: str) -> ValidationResult:
        raw = (sql or "").strip()
        if not raw:
            return ValidationResult(False, raw, "空 SQL")

        stripped = _STRIP_RE.sub(" ", raw)

        body = stripped.rstrip().rstrip(";")
        if ";" in body:
            return ValidationResult(False, raw, "检测到多语句/堆叠查询", body.count(";") + 1)

        tokens = [t.upper() for t in _TOKEN_RE.findall(stripped)]
        if not tokens:
            return ValidationResult(False, raw, "无有效词元")

        if tokens[0] not in {"SELECT", "WITH"}:
            return ValidationResult(False, raw, f"仅允许 SELECT/WITH，实际为 {tokens[0]}")

        hit = self.dangerous.intersection(tokens)
        if hit:
            return ValidationResult(False, raw, f"包含危险关键字：{', '.join(sorted(hit))}")

        return ValidationResult(True, raw.rstrip().rstrip(";"), "")


# ── 错误诊断 ────────────────────────────────────────────────────────────────

_MISSING_COL_RE = re.compile(r"no such column:?\s*([A-Za-z0-9_.\u4e00-\u9fff]+)", re.I)
_MISSING_TBL_RE = re.compile(r"no such table:?\s*([A-Za-z0-9_.\u4e00-\u9fff]+)", re.I)
_AMBIGUOUS_RE = re.compile(r"ambiguous column name:?\s*([A-Za-z0-9_.]+)", re.I)
_SYNTAX_RE = re.compile(r'near "([^"]+)": syntax error', re.I)


@dataclass
class Diagnosis:
    """错误诊断：把原始异常翻译成 LLM 可执行的修复提示。"""

    kind: str  # missing_column / missing_table / ambiguous / syntax / other
    subject: str = ""
    suggestions: list[str] = field(default_factory=list)
    raw_error: str = ""

    def as_prompt(self) -> str:
        if self.kind == "missing_column":
            s = f"列 `{self.subject}` 不存在。"
            if self.suggestions:
                s += f"schema 中最相近的列是：{', '.join(self.suggestions)}。请改用正确列名。"
            else:
                s += "请对照 schema 使用存在的列名。"
            return s
        if self.kind == "missing_table":
            s = f"表 `{self.subject}` 不存在。"
            if self.suggestions:
                s += f"schema 中最相近的表是：{', '.join(self.suggestions)}。"
            return s
        if self.kind == "ambiguous":
            return f"列 `{self.subject}` 出现在多个表中，请加表前缀限定。"
        if self.kind == "syntax":
            return f"`{self.subject}` 附近有语法错误，请检查该处的 SQL 结构。"
        return f"执行失败：{self.raw_error}。请修正后重新生成。"


class ErrorDiagnoser:
    """从执行异常中提取实体，并用 difflib 在 schema 里找相近候选。"""

    def __init__(self, columns: list[str] | None = None, tables: list[str] | None = None) -> None:
        self.columns = columns or []
        self.tables = tables or []

    def _close(self, name: str, pool: list[str], n: int = 3) -> list[str]:
        if not pool:
            return []
        # difflib 对中英文混合列名同样有效
        return difflib.get_close_matches(name, pool, n=n, cutoff=0.4)

    def diagnose(self, error: str) -> Diagnosis:
        err = str(error)
        m = _MISSING_COL_RE.search(err)
        if m:
            name = m.group(1).split(".")[-1]
            return Diagnosis("missing_column", name, self._close(name, self.columns), err)
        m = _MISSING_TBL_RE.search(err)
        if m:
            return Diagnosis("missing_table", m.group(1), self._close(m.group(1), self.tables), err)
        m = _AMBIGUOUS_RE.search(err)
        if m:
            return Diagnosis("ambiguous", m.group(1), [], err)
        m = _SYNTAX_RE.search(err)
        if m:
            return Diagnosis("syntax", m.group(1), [], err)
        return Diagnosis("other", "", [], err)


# ── 自修复闭环 ──────────────────────────────────────────────────────────────


@dataclass
class HealOutcome:
    ok: bool
    sql: str = ""
    rows: list[tuple] | None = None
    columns: list[str] | None = None
    rounds: int = 0
    history: list[dict] = field(default_factory=list)  # 每轮的 sql/error/diagnosis
    elapsed_ms: float = 0.0
    reason: str = ""


_REPAIR_PROMPT = """你上一轮生成的 SQL 执行失败。

## 原始问题
{question}

## 数据库 schema
{schema}

## 失败的 SQL
```sql
{sql}
```

## 诊断
{diagnosis}

请只输出修正后的完整 SQL（单条 SELECT/WITH 查询），不要输出解释文字。"""


class SelfHealingSQL:
    """生成 → 校验 → 执行 → 诊断 → 回灌重生成 的闭环控制器。

    Parameters
    ----------
    llm_fn : Callable[[str], str]
        接收 prompt 返回文本的 LLM 调用函数（与 sql_gen 复用同一个）。
    generate_fn : Callable[[str], str] | None
        首轮 SQL 生成函数（如 sql_gen.generate）。缺省时用 llm_fn 直接生成。
    max_rounds : int
        最大修复轮数（含首轮），默认 3。
    row_limit : int
        无 LIMIT 时自动追加的行数上限。
    context_layer : Any | None
        语义上下文层（如 ``SemanticContextLayer``）实例。每轮执行结果会回灌：
        成功 → ``remember_success(question, sql)``，失败 → ``record_failure(question, sql)``，
        使 ``sql_gen`` 的「越用越准」闭环在真实流量里自转（对应 WrenAI 成功记忆+失败回灌）。
    feedback_fn : Callable[[str, str, bool], None] | None
        更灵活的回灌入口：优先于 ``context_layer`` 被调用（入参 question, sql, success）。
        可直接接 ``SQLGenerator.feedback``，让生成器成为唯一集成点。
    breaker : FeedbackCircuitBreaker | None
        反馈健康度熔断（负例熔断 / 信任衰减守门人）。非空时，每次执行结果先喂给
        ``breaker.observe``；若 ``breaker`` 处于 OPEN 状态则**暂停回灌**并告警，
        防止坏 SQL 在 schema 漂移时持续污染语义层。详见 ``engine/feedback_guard.py``。
    """

    def __init__(
        self,
        llm_fn: Callable[[str], str],
        generate_fn: Callable[[str], str] | None = None,
        max_rounds: int = 3,
        row_limit: int = 1000,
        dangerous: tuple[str, ...] = DEFAULT_DANGEROUS,
        context_layer: Any | None = None,
        feedback_fn: Callable[[str, str, bool], None] | None = None,
        breaker: Any | None = None,
    ) -> None:
        self.llm_fn = llm_fn
        self.generate_fn = generate_fn
        self.max_rounds = max(1, max_rounds)
        self.row_limit = row_limit
        self.validator = TokenValidator(dangerous)
        self.context_layer = context_layer
        self.feedback_fn = feedback_fn
        self.breaker = breaker

    # -- 反馈闭环（把真实执行结果回灌语义层 / 回调） ----------------------------

    def _emit_feedback(
        self, question: str, sql: str, success: bool, note: str | None = None
    ) -> None:
        """执行结果回灌。先经过 ``breaker`` 健康度闸门，再写 ``feedback_fn``/``context_layer``。

        反馈失败必须不影响主干流程（记录日志后静默）。``breaker`` 处于 OPEN 时
        跳过写回（熔断），但 ``observe`` 始终执行以保证可自动恢复。``note``
        为失败原因（执行诊断），用于语义层 ``known_pitfalls`` 提炼避坑清单。
        """
        if self.breaker is not None:
            self.breaker.observe(success)
            if not self.breaker.allow_feedback():
                self.breaker.alert(question, sql, success)
                return
        if self.feedback_fn is not None:
            try:
                try:
                    self.feedback_fn(question, sql, success, note)
                except TypeError:  # 兼容仅接受 3 参数的旧式回调
                    self.feedback_fn(question, sql, success)
            except Exception as _exc:  # pragma: no cover - 反馈不应阻断主干
                logger.debug("feedback_fn 调用失败", exc_info=True)
            return
        if self.context_layer is not None:
            try:
                if hasattr(self.context_layer, "feedback"):
                    self.context_layer.feedback(question, sql, success, note)
                elif success:
                    self.context_layer.remember_success(question, sql)
                else:
                    self.context_layer.record_failure(question, sql, note)
            except Exception as _exc:  # pragma: no cover
                logger.debug("context_layer 回灌失败", exc_info=True)

    # -- schema 内省（SQLite） ------------------------------------------------

    @staticmethod
    def introspect(conn: Any) -> tuple[list[str], list[str], str]:
        """返回 (columns, tables, schema_text)。仅支持 sqlite3 连接。"""
        tables: list[str] = []
        columns: list[str] = []
        lines: list[str] = []
        try:
            cur = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
            tables = [r[0] for r in cur.fetchall()]
            for t in tables:
                cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{t}")').fetchall()]
                columns.extend(cols)
                lines.append(f"表 {t}: {', '.join(cols)}")
        except Exception as exc:  # pragma: no cover
            logger.warning("schema 内省失败: %s", exc)
        return columns, tables, "\n".join(lines)

    # -- 主流程 ---------------------------------------------------------------

    def _generate_initial_sql(self, question: str, schema: str, context: str) -> str:
        if self.generate_fn is not None:
            return _extract_sql(self.generate_fn(question))
        prompt = (
            f"根据以下 schema 为问题生成单条 SQLite SELECT 查询，只输出 SQL。\n"
            f"{context}\n## schema\n{schema}\n## 问题\n{question}"
        )
        return _extract_sql(self.llm_fn(prompt))

    def _try_execute(
        self, rnd: int, sql: str, conn: Any, diagnoser: ErrorDiagnoser, history: list[dict]
    ) -> tuple[bool, Any, Any, Any]:
        v = self.validator.validate(sql)
        if not v.ok:
            history.append({"round": rnd, "sql": sql, "error": v.reason, "stage": "validate"})
            return False, Diagnosis("other", raw_error=f"安全校验未通过：{v.reason}"), None, None
        exec_sql = _ensure_limit(v.sql, self.row_limit)
        try:
            cur = conn.execute(exec_sql)
            rows = cur.fetchall()
            cols = [d[0] for d in cur.description] if cur.description else []
            history.append({"round": rnd, "sql": exec_sql, "error": None, "stage": "ok"})
            return True, exec_sql, rows, cols
        except Exception as exc:
            diag = diagnoser.diagnose(str(exc))
            history.append(
                {
                    "round": rnd,
                    "sql": exec_sql,
                    "error": str(exc),
                    "stage": "execute",
                    "diagnosis": diag.kind,
                }
            )
            return False, diag, None, None

    def run(
        self,
        question: str,
        conn: Any,
        schema_text: str = "",
        context: str = "",
    ) -> HealOutcome:
        t0 = time.perf_counter()
        columns, tables, auto_schema = self.introspect(conn)
        schema = schema_text or auto_schema
        diagnoser = ErrorDiagnoser(columns, tables)
        history: list[dict] = []

        sql = self._generate_initial_sql(question, schema, context)

        for rnd in range(1, self.max_rounds + 1):
            ok, diag_or_sql, rows, cols = self._try_execute(rnd, sql, conn, diagnoser, history)
            if ok:
                self._emit_feedback(question, diag_or_sql, True)
                return HealOutcome(
                    True,
                    diag_or_sql,
                    rows,
                    cols,
                    rnd,
                    history,
                    (time.perf_counter() - t0) * 1000,
                )
            diag = diag_or_sql

            if rnd >= self.max_rounds:
                break

            repair = _REPAIR_PROMPT.format(
                question=question, schema=schema, sql=sql, diagnosis=diag.as_prompt()
            )
            sql = _extract_sql(self.llm_fn(repair))

        self._emit_feedback(
            question,
            sql,
            False,
            note=history[-1].get("error") or "达到最大修复轮数",
        )
        return HealOutcome(
            False,
            sql,
            None,
            None,
            len(history),
            history,
            (time.perf_counter() - t0) * 1000,
            reason=history[-1].get("error") or "达到最大修复轮数",
        )


# ── 工具函数 ────────────────────────────────────────────────────────────────

_SQL_BLOCK_RE = re.compile(r"```(?:sql)?\s*(.+?)```", re.S | re.I)


def _extract_sql(text: str) -> str:
    """从 LLM 输出中提取 SQL（优先取代码块）。"""
    if not text:
        return ""
    m = _SQL_BLOCK_RE.search(text)
    if m:
        return m.group(1).strip()
    return text.strip()


def _ensure_limit(sql: str, limit: int) -> str:
    """无 LIMIT 时追加行数上限，防止全表拉取拖垮会话。"""
    if re.search(r"\bLIMIT\s+\d+", sql, re.I):
        return sql
    return f"{sql.rstrip().rstrip(';')} LIMIT {limit}"
