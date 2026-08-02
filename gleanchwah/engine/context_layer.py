"""SemanticContextLayer — 复刻 WrenAI 的"开放上下文层"（Open Context Layer）。

## 移植来源与动机

WrenAI（https://github.com/Canner/WrenAI）是第一梯队的开源 GenBI 引擎，
它对"纯 LLM Text-to-SQL 不可信"问题的解法不是更大的模型，而是三层上下文：

1. **MDL 语义建模** —— 统一管理业务指标、口径、关联关系（"营收"到底
   是哪列、怎么算），从根源消除 LLM 瞎猜；
2. **成功查询记忆库**（WrenAI 用 LanceDB）—— 沉淀历史上执行成功的
   (问题, SQL) 对，新问题先检索相似案例做 few-shot；
3. **instructions.md 业务知识** —— 全部代码化、Git 可托管、可评审回滚。

本模块把这三层浓缩为轻量实现，零外部依赖（sqlite3 + FTS5），
与 ``self_healing_sql.SelfHealingSQL`` 直接对接：

    ctx = SemanticContextLayer(workdir)
    ctx.define_metric("PE发货量", "SUM(qty)", "shipments",
                      note="仅统计 PE 管材，不含配件")
    ctx.add_alias("发货量", "qty")

    healer = SelfHealingSQL(llm_fn)
    outcome = healer.run(q, conn, context=ctx.build_context(q))
    if outcome.ok:
        ctx.remember_success(q, outcome.sql)   # 闭环沉淀

## 与原项目的关系

glean-chwah 的 ``engine/sql_gen.py`` 直接拿裸 schema 生成 SQL——正是
WrenAI 批判的"普通语义层只解决表结构，缺失完整业务上下文"。本模块
作为增强层插在 sql_gen 之前，不改动原文件。
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)


# ── 语义模型（MDL 的轻量版） ────────────────────────────────────────────────


@dataclass
class Metric:
    """业务指标定义：名称 → SQL 表达式 + 口径说明。"""

    name: str  # 业务名，如 "PE发货量"
    expression: str  # SQL 表达式，如 "SUM(qty)"
    table: str = ""  # 所属表
    note: str = ""  # 口径说明，如 "仅统计PE管材，不含配件"
    unit: str = ""  # 单位，如 "吨"


@dataclass
class SemanticModel:
    """可序列化的语义模型（对应 WrenAI 的 MDL + instructions.md）。

    存为 JSON + 自动导出 instructions.md，两者都可进 Git 做版本管理。
    """

    metrics: dict[str, Metric] = field(default_factory=dict)
    aliases: dict[str, str] = field(default_factory=dict)  # 业务词 → 列名
    join_hints: list[str] = field(default_factory=list)  # 表关联规则
    instructions: list[str] = field(default_factory=list)  # 自由业务规则

    def to_json(self) -> str:
        return json.dumps(
            {
                "metrics": {k: asdict(v) for k, v in self.metrics.items()},
                "aliases": self.aliases,
                "join_hints": self.join_hints,
                "instructions": self.instructions,
            },
            ensure_ascii=False,
            indent=2,
        )

    @classmethod
    def from_json(cls, text: str) -> SemanticModel:
        data = json.loads(text)
        m = cls()
        m.metrics = {k: Metric(**v) for k, v in data.get("metrics", {}).items()}
        m.aliases = data.get("aliases", {})
        m.join_hints = data.get("join_hints", [])
        m.instructions = data.get("instructions", [])
        return m

    def to_markdown(self) -> str:
        """导出 WrenAI 风格的 instructions.md，供人工评审 / Git diff。"""
        lines = ["# 业务语义模型（自动生成，可人工修订）", ""]
        if self.metrics:
            lines += [
                "## 指标口径",
                "",
                "| 指标 | 表达式 | 表 | 单位 | 口径说明 |",
                "|---|---|---|---|---|",
            ]
            for m in self.metrics.values():
                lines.append(f"| {m.name} | `{m.expression}` | {m.table} | {m.unit} | {m.note} |")
            lines.append("")
        if self.aliases:
            lines += ["## 业务词 → 列名映射", ""]
            lines += [f"- **{k}** → `{v}`" for k, v in self.aliases.items()]
            lines.append("")
        if self.join_hints:
            lines += ["## 表关联规则", ""]
            lines += [f"- {h}" for h in self.join_hints]
            lines.append("")
        if self.instructions:
            lines += ["## 业务规则", ""]
            lines += [f"- {i}" for i in self.instructions]
            lines.append("")
        return "\n".join(lines)

    def to_prompt_context(self) -> str:
        """供 SQL 生成侧消费的紧凑上下文（对应文档 2.1 ``to_prompt_context``）。

        与 ``to_markdown`` 不同：不追求人读排版，只输出生成器需要的最小信息
        （指标口径 + 业务词 + 关联 + 规则），可被 ``build_context`` 复用。
        """
        lines: list[str] = []
        if self.metrics:
            lines.append("指标口径（必须遵守）:")
            for m in self.metrics.values():
                line = f"- {m.name} = {m.expression}"
                if m.unit:
                    line += f" [{m.unit}]"
                if m.note:
                    line += f"：{m.note}"
                lines.append(line)
        if self.aliases:
            lines.append("业务词映射:")
            lines += [f"- {k} → {v}" for k, v in self.aliases.items()]
        if self.join_hints:
            lines.append("表关联规则:")
            lines += [f"- {h}" for h in self.join_hints]
        if self.instructions:
            lines.append("业务规则:")
            lines += [f"- {i}" for i in self.instructions]
        return "\n".join(lines)

    def to_tmdl(self) -> str:
        """导出 Power BI TMDL 风格的可编辑语义模型文本（人读 + Git 版本化）。

        对应论文/行业趋势里「语义模型即可编辑文本」(Power BI TMDL、WrenAI
        MDL)的做法：模型不再是黑盒，而是可评审、可 diff、可回滚的文本工件。
        每行一个实体，用 `` | `` 分隔字段，``#`` 开头为注释，可被人工直接修订。
        """
        lines = ["# glean-chwah Semantic Model (TMDL-style, editable)", ""]
        for m in self.metrics.values():
            note = m.note.replace("|", "/")  # 避免破坏字段分隔符
            lines.append(f"metric {m.name} | {m.expression} | {m.table} | {m.unit} | {note}")
        if self.aliases:
            lines.append("")
            for k, v in self.aliases.items():
                lines.append(f"alias {k} -> {v}")
        if self.join_hints:
            lines.append("")
            for h in self.join_hints:
                lines.append(f"join {h}")
        if self.instructions:
            lines.append("")
            for i in self.instructions:
                lines.append(f"instruction {i}")
        return "\n".join(lines)

    @classmethod
    def from_tmdl(cls, text: str) -> SemanticModel:
        """从 TMDL 文本解析回语义模型（与 ``to_tmdl`` 互逆）。"""
        m = cls()
        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("metric "):
                parts = [p.strip() for p in line[7:].split(" | ")]
                if len(parts) >= 2 and parts[0]:
                    name = parts[0]
                    m.metrics[name] = Metric(
                        name=name,
                        expression=parts[1],
                        table=parts[2] if len(parts) > 2 else "",
                        unit=parts[3] if len(parts) > 3 else "",
                        note=parts[4] if len(parts) > 4 else "",
                    )
            elif line.startswith("alias "):
                kv = line[6:].split(" -> ")
                if len(kv) == 2:
                    m.aliases[kv[0].strip()] = kv[1].strip()
            elif line.startswith("join "):
                m.join_hints.append(line[5:].strip())
            elif line.startswith("instruction "):
                m.instructions.append(line[12:].strip())
        return m


# ── 上下文层主类 ────────────────────────────────────────────────────────────


_CJK_RE = re.compile(r"[\u4e00-\u9fff]+|[A-Za-z0-9_]+")


def _tokenize(text: str) -> list[str]:
    """中英混合分词：中文按 2-gram，英文/数字按词。

    FTS5 的 unicode61 分词器会把连续中文当成**单个词元**（“各基地发货量排名”
    整串是一个 token），导致任何子串查询都匹配不上。解法是绕开它的分词器：
    写入和查询两侧都先用本函数预分词，FTS 索引里存的是空格分隔的词元串。
    """
    tokens: list[str] = []
    for seg in _CJK_RE.findall(text or ""):
        if re.match(r"[\u4e00-\u9fff]", seg):
            if len(seg) == 1:
                tokens.append(seg)
            else:
                tokens.extend(seg[i : i + 2] for i in range(len(seg) - 1))
        else:
            tokens.append(seg.lower())
    seen: set[str] = set()
    return [t for t in tokens if not (t in seen or seen.add(t))]


def _tok_index(text: str) -> str:
    """写入侧：空格分隔的词元串（作为 FTS 索引内容）。"""
    return " ".join(_tokenize(text))


def _tok_query(text: str) -> str:
    """查询侧：OR 连接的词元查询。"""
    return " OR ".join(f'"{t}"' for t in _tokenize(text)[:24])


class SemanticContextLayer:
    """业务语义 + 成功查询记忆，二合一的上下文构建器。

    Parameters
    ----------
    workdir : str | Path
        持久化目录。生成三个文件：
        - ``semantic_model.json``   语义模型（机器读）
        - ``instructions.md``       语义模型（人读 / Git 评审）
        - ``query_memory.db``       成功查询记忆库（sqlite + FTS5）
    """

    def __init__(self, workdir: str | Path) -> None:
        self.workdir = Path(workdir)
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.model_path = self.workdir / "semantic_model.json"
        self.md_path = self.workdir / "instructions.md"
        self.db_path = self.workdir / "query_memory.db"

        self.model = (
            SemanticModel.from_json(self.model_path.read_text("utf-8"))
            if self.model_path.exists()
            else SemanticModel()
        )
        self._conn = sqlite3.connect(str(self.db_path))
        self._init_db()

    def _init_db(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS query_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                sql TEXT NOT NULL,
                success INTEGER NOT NULL DEFAULT 1,
                hits INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL
            );
            -- 独立 FTS 表，存**预分词后**的问题文本（绕开 unicode61 对中文的整串分词）
            CREATE VIRTUAL TABLE IF NOT EXISTS query_fts USING fts5(question_tok);
            """
        )
        self._conn.commit()
        # 兼容旧库：新增 trust 列（信任衰减用）。已存在则静默跳过。
        try:
            self._conn.execute("ALTER TABLE query_log ADD COLUMN trust REAL DEFAULT 1.0")
            self._conn.commit()
        except sqlite3.OperationalError:
            pass
        # 兼容旧库：新增 note 列（失败原因，供 known_pitfalls 提炼避坑清单）。
        try:
            self._conn.execute("ALTER TABLE query_log ADD COLUMN note TEXT DEFAULT ''")
            self._conn.commit()
        except sqlite3.OperationalError:
            pass

    # -- 语义模型维护 ----------------------------------------------------------

    def define_metric(
        self, name: str, expression: str, table: str = "", note: str = "", unit: str = ""
    ) -> None:
        self.model.metrics[name] = Metric(name, expression, table, note, unit)
        self._save_model()

    def add_alias(self, business_term: str, column: str) -> None:
        self.model.aliases[business_term] = column
        self._save_model()

    def add_join_hint(self, hint: str) -> None:
        if hint not in self.model.join_hints:
            self.model.join_hints.append(hint)
            self._save_model()

    def add_instruction(self, rule: str) -> None:
        if rule not in self.model.instructions:
            self.model.instructions.append(rule)
            self._save_model()

    def _save_model(self) -> None:
        self.model_path.write_text(self.model.to_json(), "utf-8")
        self.md_path.write_text(self.model.to_markdown(), "utf-8")

    # -- 成功查询记忆（WrenAI: LanceDB → 此处: FTS5） ---------------------------

    def remember_success(self, question: str, sql: str) -> None:
        """执行成功后回写，形成"越用越准"的闭环。重复问题只更新命中数。"""
        cur = self._conn.execute(
            "SELECT id FROM query_log WHERE question = ? AND sql = ?", (question, sql)
        )
        row = cur.fetchone()
        if row:
            self._conn.execute(
                "UPDATE query_log SET hits = hits + 1, trust = 1.0 WHERE id = ?", (row[0],)
            )
        else:
            cur = self._conn.execute(
                "INSERT INTO query_log(question, sql, success, created_at, trust) VALUES (?,?,1,?,1.0)",
                (question, sql, time.time()),
            )
            self._conn.execute(
                "INSERT INTO query_fts(rowid, question_tok) VALUES (?, ?)",
                (cur.lastrowid, _tok_index(question)),
            )
        self._conn.commit()

    def recall_similar(self, question: str, k: int = 3) -> list[dict]:
        """检索相似历史问题的成功 SQL，做 few-shot 示例。"""
        match = _tok_query(question)
        if not match:
            return []
        try:
            cur = self._conn.execute(
                """
                SELECT q.question, q.sql, q.hits, bm25(query_fts) * q.trust AS score
                FROM query_fts JOIN query_log q ON q.id = query_fts.rowid
                WHERE query_fts MATCH ? AND q.success = 1
                ORDER BY score LIMIT ?
                """,
                (match, k),
            )
            return [{"question": r[0], "sql": r[1], "hits": r[2]} for r in cur.fetchall()]
        except sqlite3.OperationalError as exc:
            logger.warning("FTS 检索失败: %s", exc)
            return []

    def record_failure(self, question: str, sql: str, note: str | None = None) -> None:
        """执行失败后回写，标记为负例（recall 排序时天然降权）。

        与 ``remember_success`` 对称：成功沉淀正例、失败沉淀负例，使语义层
        既能「越用越准」也能「越用越避坑」（对应 WrenAI 成功记忆 + 失败回灌）。
        ``note`` 记录失败原因（如执行诊断），供 ``known_pitfalls`` 提炼避坑清单。
        """
        self._conn.execute(
            "INSERT INTO query_log(question, sql, success, created_at, note) VALUES (?,?,0,?,?)",
            (question, sql, time.time(), note or ""),
        )
        self._conn.commit()

    def feedback(self, question: str, sql: str, success: bool, note: str | None = None) -> None:
        """统一回灌入口（文档 2.3，含可选 note）。

        成功 → ``remember_success``；失败 → ``record_failure``（带原因 note）。
        这是执行侧调用 ``SQLGenerator.feedback`` 时最终落地的语义层方法。
        """
        if success:
            self.remember_success(question, sql)
        else:
            self.record_failure(question, sql, note)

    def recall_exact(self, question: str) -> str | None:
        """精确匹配：返回该问题曾成功执行过的 SQL（无则 None）。

        供 ``SQLGenerator.generate`` 的「快路径」复用——同一问题若已有成功
        SQL，直接返回并计命中，跳过 LLM/模板生成（对应文档「命中成功记忆直接复用」）。
        """
        try:
            cur = self._conn.execute(
                "SELECT sql FROM query_log WHERE question = ? AND success = 1 LIMIT 1",
                (question,),
            )
            row = cur.fetchone()
            return row[0] if row else None
        except sqlite3.OperationalError:
            return None

    def known_pitfalls(self, min_count: int = 1, limit: int = 10) -> list[dict]:
        """从失败记录中提炼避坑清单（对应文档 ``known_pitfalls()``）。

        扫描 ``success=0`` 的 SQL，用一组启发式检测器识别常见反模式；若失败带
        ``note``（执行原因），也一并纳入。返回按出现频次降序的清单，供
        ``build_context`` 注入 LLM 提示，使「越用越避坑」可见、可用。
        """
        rows = self._conn.execute(
            "SELECT sql, COALESCE(note, '') FROM query_log WHERE success = 0"
        ).fetchall()
        tally: dict[str, dict] = {}

        def _bump(code: str, desc: str, example: str) -> None:
            e = tally.setdefault(
                code, {"code": code, "description": desc, "count": 0, "examples": []}
            )
            e["count"] += 1
            if example and len(e["examples"]) < 3:
                e["examples"].append(example)

        for sql, note in rows:
            s = (sql or "").lower()
            if s.strip().startswith("select") and "limit" not in s:
                _bump("NO_LIMIT", "查询务必加 LIMIT，避免生产环境全表扫描拖垮数据库", sql)
            if re.search(r"select\s+\*", s):
                _bump("SELECT_STAR", "避免 SELECT *，应显式列出所需列", sql)
            if note:
                _bump("FAIL:" + note[:36], f"曾失败：{note}", sql)
        out = [v for v in tally.values() if v["count"] >= min_count]
        out.sort(key=lambda v: v["count"], reverse=True)
        return out[:limit]

    def forget_stale(self, max_age_days: int = 30) -> int:
        """清理陈旧记忆：超过 N 天、从未被命中(success=1 且 hits=0)的条目。

        对应记忆系统的「遗忘」机制——不活跃的沉淀会占用检索召回、稀释 few-shot
        质量，定期老化保持语义层精简。返回删除条数。
        """
        cutoff = time.time() - max_age_days * 86400.0
        cur = self._conn.execute(
            "DELETE FROM query_log WHERE created_at < ? AND hits = 0 AND success = 1",
            (cutoff,),
        )
        self._conn.commit()
        return cur.rowcount

    def stats(self) -> dict:
        """语义层运行快照：成功/失败条数、累计命中、指标与别名数。"""
        cur = self._conn.execute(
            "SELECT success, COUNT(*), COALESCE(SUM(hits),0) FROM query_log GROUP BY success"
        )
        out: dict[str, object] = {
            "total": 0,
            "success": 0,
            "failure": 0,
            "total_hits": 0,
        }
        for success, cnt, hits in cur.fetchall():
            out["total"] = int(out["total"]) + cnt  # type: ignore[operator]
            out["total_hits"] = int(out["total_hits"]) + hits  # type: ignore[operator]
            if success:
                out["success"] = cnt
            else:
                out["failure"] = cnt
        out["metrics"] = len(self.model.metrics)
        out["aliases"] = len(self.model.aliases)
        try:
            avg = self._conn.execute("SELECT COALESCE(AVG(trust), 1.0) FROM query_log").fetchone()[
                0
            ]
            out["avg_trust"] = round(float(avg), 4)
        except sqlite3.OperationalError:
            out["avg_trust"] = 1.0
        return out

    def decay_trust(self, half_life_days: float = 30.0) -> int:
        """信任衰减：按条目年龄对 ``trust`` 做指数衰减。

        旧的成功 SQL 在 schema 漂移后可能失效，但其 ``hits`` 仍高、易被 few-shot 复用。
        衰减令陈旧条目在 ``recall_similar`` 排序中自然下沉（score = bm25 * trust），
        相当于给「曾经成功」打一个会过期的折扣。返回受影响的条目数。

        half_life_days：信任减半所需的天数（默认 30）。越小衰减越快。
        """
        now = time.time()
        rows = self._conn.execute("SELECT id, created_at, trust FROM query_log").fetchall()
        for rid, created, trust in rows:
            age_days = max(0.0, (now - float(created)) / 86400.0)
            factor = 0.5 ** (age_days / max(0.001, half_life_days))
            new_trust = round(float(trust) * factor, 4)
            self._conn.execute("UPDATE query_log SET trust = ? WHERE id = ?", (new_trust, rid))
        self._conn.commit()
        return len(rows)

    # -- TMDL 风格的语义模型导出/导入（可编辑文本工件） -------------------------

    def export_tmdl(self, path: str | Path | None = None) -> str:
        """导出 TMDL 文本；给定 path 时同时落盘，可直接进 Git 做版本管理。"""
        text = self.model.to_tmdl()
        if path is not None:
            Path(path).write_text(text, "utf-8")
        return text

    def load_tmdl(self, text: str) -> None:
        """从 TMDL 文本载入并覆盖语义模型，立即落盘（json + md）。"""
        self.model = SemanticModel.from_tmdl(text)
        self._save_model()

    # -- 上下文构建（喂给 SQL 生成器的最终产物） --------------------------------

    def build_context(self, question: str, k: int = 3) -> str:
        """组装完整业务上下文：语义模型 + 相似成功案例。

        产出直接作为 ``SelfHealingSQL.run(context=...)`` 参数。
        """
        parts: list[str] = []

        rel_metrics = [
            m
            for m in self.model.metrics.values()
            if m.name in question or (m.table and m.table in question)
        ] or list(self.model.metrics.values())[:5]
        if rel_metrics:
            parts.append("## 指标口径（必须遵守）")
            parts += [
                f"- {m.name} = `{m.expression}`"
                + (f"（表 {m.table}）" if m.table else "")
                + (f"，{m.note}" if m.note else "")
                for m in rel_metrics
            ]

        rel_alias = {k: v for k, v in self.model.aliases.items() if k in question}
        if rel_alias:
            parts.append("## 业务词映射")
            parts += [f"- “{k}” 指列 `{v}`" for k, v in rel_alias.items()]

        if self.model.join_hints:
            parts.append("## 表关联规则")
            parts += [f"- {h}" for h in self.model.join_hints]

        if self.model.instructions:
            parts.append("## 业务规则")
            parts += [f"- {i}" for i in self.model.instructions]

        examples = self.recall_similar(question, k)
        if examples:
            parts.append("## 历史成功查询（参考其写法）")
            for ex in examples:
                parts.append(f"问题：{ex['question']}\n```sql\n{ex['sql']}\n```")

        pitfalls = self.known_pitfalls()
        if pitfalls:
            parts.append("## 历史失败避坑（务必避免）")
            for p in pitfalls:
                parts.append(f"- {p['description']}")

        return "\n".join(parts)

    def close(self) -> None:
        self._conn.close()
