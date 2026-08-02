"""SQLGenerator — natural language to SQL query generator.

Converts natural language queries into SQL using LLM or template
patterns, with schema-aware context and safety validation.
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field
from typing import Any

from gleanchwah.core.models import ModelFactory

logger = logging.getLogger(__name__)


def _run_coroutine(coro: Any) -> Any:
    """Run a coroutine from sync context, handling nested event loops."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            import concurrent.futures

            with concurrent.futures.ThreadPoolExecutor() as pool:
                return pool.submit(asyncio.run, coro).result()
        return loop.run_until_complete(coro)
    except RuntimeError:
        return asyncio.run(coro)


# ── Schema model (semantic path: offline schema-driven NL→SQL) ──────────

_NUMERIC = {
    "int",
    "integer",
    "bigint",
    "smallint",
    "tinyint",
    "serial",
    "real",
    "float",
    "double",
    "decimal",
    "numeric",
    "number",
    "money",
}

_CJK = r"[一-鿿]+"


@dataclass
class _Column:
    name: str
    type: str = "text"
    comment: str = ""
    is_measure: bool = False


@dataclass
class _Table:
    name: str
    comment: str = ""
    columns: list[_Column] = field(default_factory=list)


@dataclass
class SQLResult:
    """Result of SQL generation."""

    sql: str
    natural_query: str
    confidence: float
    validated: bool = False
    tables_used: list[str] = field(default_factory=list)
    error: str | None = None


class SQLGenerator:
    """Natural language to SQL query generator.

    Uses either an LLM or template patterns to convert natural language
    into SQL queries with schema awareness.
    """

    # Aggregation verbs → SQL function.  Chinese (substring match) then
    # English (word-boundary regex).  Sorted so longer phrases win.
    _ZH_AGG = [
        ("计数", "COUNT"),
        ("数量", "COUNT"),
        ("多少", "COUNT"),
        ("几个", "COUNT"),
        ("总和", "SUM"),
        ("合计", "SUM"),
        ("总额", "SUM"),
        ("共计", "SUM"),
        ("总数", "SUM"),
        ("平均", "AVG"),
        ("均值", "AVG"),
        ("均价", "AVG"),
        ("最大", "MAX"),
        ("最高", "MAX"),
        ("最多", "MAX"),
        ("最小", "MIN"),
        ("最低", "MIN"),
        ("最少", "MIN"),
    ]
    _EN_AGG = {
        "count": "COUNT",
        "counts": "COUNT",
        "how many": "COUNT",
        "total": "SUM",
        "totals": "SUM",
        "sum": "SUM",
        "average": "AVG",
        "avg": "AVG",
        "mean": "AVG",
        "maximum": "MAX",
        "max": "MAX",
        "highest": "MAX",
        "largest": "MAX",
        "minimum": "MIN",
        "min": "MIN",
        "lowest": "MIN",
        "smallest": "MIN",
    }

    def __init__(
        self,
        schema: dict[str, Any] | None = None,
        model_factory: ModelFactory | None = None,
        dangerous_keywords: list[str] | None = None,
    ) -> None:
        """Initialize the SQL generator.

        Args:
            schema: Dict of table_name → {columns: [...], description: str}
            model_factory: ModelFactory instance for LLM-based generation.
            dangerous_keywords: SQL keywords that are blocked (default: DROP, DELETE, etc.)
        """
        self._schema = schema or {}
        self._model_factory = model_factory
        self._dangerous = dangerous_keywords or [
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
        ]

    def generate(
        self,
        query: str,
        table: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> SQLResult:
        """Generate a SQL query from natural language.

        Args:
            query: Natural language query.
            table: Optional table name hint.
            context: Optional context (filters, dimensions, measures).

        Returns:
            A ``SQLResult`` with the generated SQL.
        """
        if self._model_factory:
            return self._generate_with_llm(query, table, context)
        # Offline schema-driven semantic parser (no LLM key required) when a
        # real schema is present and the caller did NOT supply explicit context
        # (which routes to the backward-compatible template path).
        if self._schema and not context:
            return self._generate_semantic(query, table)
        return self._generate_template(query, table, context)

    def _generate_with_llm(
        self,
        query: str,
        table: str | None,
        context: dict | None,
    ) -> SQLResult:
        """Generate SQL using LLM."""
        schema_str = self._format_schema(table)
        prompt = (
            f"Generate a SQL SELECT query for this request.\n\n"
            f"Schema:\n{schema_str}\n\n"
            f"Query: {query}\n\n"
            f"Rules:\n"
            f"1. Only SELECT statements allowed.\n"
            f"2. Use table aliases where appropriate.\n"
            f"3. Add LIMIT 100 unless specified otherwise.\n"
            f"4. Return ONLY the SQL, no explanation.\n"
        )

        try:
            response = self._model_factory.chat(
                provider="deepseek",
                model="deepseek-v4-flash",
                messages=[
                    {
                        "role": "system",
                        "content": "You generate SQL queries. Return only valid SQL.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                max_tokens=1024,
            )
            if asyncio.iscoroutine(response):
                response = _run_coroutine(response)

            sql = self._extract_sql(response)
            validated_sql = self._validate(sql)

            return SQLResult(
                sql=validated_sql,
                natural_query=query,
                confidence=0.8,
                validated=True,
                tables_used=[table] if table else [],
            )

        except Exception as e:
            logger.exception("LLM SQL generation failed")
            return SQLResult(
                sql="",
                natural_query=query,
                confidence=0.0,
                error=str(e),
            )

    def _generate_template(
        self,
        query: str,
        table: str | None,
        context: dict | None,
    ) -> SQLResult:
        """Generate SQL using template patterns (no LLM required)."""
        q = query.lower()
        table_name = table or "data"

        for kw in self._dangerous:
            if kw.lower() in q:
                blocked = f"-- BLOCKED: {kw} not allowed in query"
                return SQLResult(
                    sql=blocked,
                    natural_query=query,
                    confidence=0.0,
                    validated=False,
                    tables_used=[],
                )

        agg_func = self._detect_template_agg(q)
        measures = self._build_template_measures(q, context, agg_func)
        group_by = self._build_template_group_by(q, context)
        filters = self._build_template_filters(q, context)
        order_by, limit = self._build_template_order(q)

        sql = self._assemble_template_sql(table_name, measures, filters, group_by, order_by, limit)

        safe_sql = self._validate(sql)
        is_valid = not safe_sql.startswith("-- BLOCKED")
        return SQLResult(
            sql=safe_sql,
            natural_query=query,
            confidence=0.5 if is_valid else 0.0,
            validated=is_valid,
            tables_used=[table_name] if is_valid else [],
        )

    @staticmethod
    def _detect_template_agg(q: str) -> str | None:
        agg_keywords = {
            "average": "AVG",
            "avg": "AVG",
            "mean": "AVG",
            "total": "SUM",
            "sum": "SUM",
            "count": "COUNT",
            "maximum": "MAX",
            "max": "MAX",
            "minimum": "MIN",
            "min": "MIN",
        }
        for word, func in agg_keywords.items():
            if re.search(rf"\b{re.escape(word)}\b", q):
                return func
        return None

    @staticmethod
    def _build_template_measures(q: str, context: dict | None, agg_func: str | None) -> list[str]:
        measure_cols = list((context or {}).get("measures", [])[:5]) or list(
            (context or {}).get("dimensions", [])[:1],
        )
        if agg_func == "COUNT":
            return ["COUNT(*) as count"]
        if agg_func is not None:
            return (
                [f"{agg_func}({m}) as {m}_{agg_func.lower()}" for m in measure_cols]
                if measure_cols
                else ["*"]
            )
        if measure_cols:
            return measure_cols
        return ["*"]

    @staticmethod
    def _build_template_group_by(q: str, context: dict | None) -> list[str]:
        dim_cols = (context or {}).get("dimensions", ["base", "month", "product_line"])
        if not re.search(r"\b(by|per|each|group by)\b", q):
            return []
        return [dim for dim in dim_cols if re.search(rf"\b{re.escape(dim)}\b", q)]

    @staticmethod
    def _build_template_filters(q: str, context: dict | None) -> list[str]:
        dim_cols = (context or {}).get("dimensions", ["base", "month", "product_line"])
        filters: list[str] = []
        for dim in dim_cols:
            match = re.search(rf"\b{re.escape(dim)}\s+(?:is|=|in|:)\s+['\"]?(\w+)['\"]?", q)
            if match:
                filters.append(f"{dim} = '{match.group(1)}'")
        return filters

    @staticmethod
    def _build_template_order(q: str) -> tuple[str, int]:
        if re.search(r"\b(top|highest|largest)\b", q):
            return "DESC", 10
        if re.search(r"\b(bottom|lowest|smallest)\b", q):
            return "ASC", 10
        return "", 100

    @staticmethod
    def _assemble_template_sql(
        table_name: str,
        measures: list[str],
        filters: list[str],
        group_by: list[str],
        order_by: str,
        limit: int,
    ) -> str:
        select_clause = ", ".join(measures)
        sql = f"SELECT {select_clause}\nFROM {table_name}"
        if filters:
            sql += "\nWHERE " + " AND ".join(filters)
        if group_by:
            sql += "\nGROUP BY " + ", ".join(group_by)
        if order_by and measures != ["*"]:
            sql += f"\nORDER BY {measures[-1]} {order_by}"
        sql += f"\nLIMIT {limit}"
        return sql

    def _validate(self, sql: str) -> str:
        """Validate and sanitize SQL."""
        sql_upper = sql.upper().strip()

        # Must be SELECT
        if not sql_upper.startswith("SELECT"):
            return f"-- BLOCKED: Non-SELECT query\n{sql}"

        # Check for dangerous keywords
        for kw in self._dangerous:
            if kw in sql_upper:
                return f"-- BLOCKED: {kw} not allowed in query"

        # Remove trailing semicolons (safety)
        sql = sql.rstrip(";")

        return sql

    def explain_check(self, sql: str, conn: Any) -> tuple[bool, str]:
        """Pre-flight the generated SQL with SQLite ``EXPLAIN`` (§5.2).

        Runs ``EXPLAIN <sql>`` against a live connection so malformed SQL is
        caught *before* it reaches production execution.  Returns
        ``(ok, error_message)``.  A blocked (non-SELECT / dangerous) query is
        reported as not-ok without touching the connection.

        Args:
            sql: The SQL to check (validated first).
            conn: A DB-API connection (e.g. ``sqlite3.connect(":memory:")``).
        """
        sql = self._validate(sql)
        if sql.startswith("-- BLOCKED"):
            return False, sql
        try:
            conn.execute(f"EXPLAIN {sql}")
            return True, ""
        except Exception as exc:  # malformed SQL — never mask as success
            logger.warning("EXPLAIN precheck failed: %s", exc)
            return False, str(exc)

    def validate_schema_access(
        self,
        sql: str,
        allowed_tables: set[str],
        allowed_columns: set[str] | None = None,
    ) -> tuple[bool, str]:
        """Ensure generated SQL only references allow-listed tables/columns (§5.2).

        A second line of defence beyond keyword blocking: even a valid SELECT
        must not touch tables/columns outside the granted schema.  Column
        enforcement is conservative — it only flags bare columns in
        ``GROUP BY`` / ``WHERE col =`` clauses, never aggregate expressions or
        aliases.  Returns ``(ok, message)``.

        Args:
            sql: The SQL to check.
            allowed_tables: Set of permitted source table names.
            allowed_columns: Optional set of permitted bare column names.
        """
        sql = self._validate(sql)
        if sql.startswith("-- BLOCKED"):
            return False, sql
        lowered = sql.lower()
        m = re.search(r"from\s+([a-z_][a-z0-9_]*)", lowered)
        if not m:
            return False, "-- BLOCKED: cannot determine source table"
        table = m.group(1)
        if table not in allowed_tables:
            return False, f"-- BLOCKED: table '{table}' not in allowed schema"

        if allowed_columns is not None:
            referenced: set[str] = set()
            for gm in re.finditer(
                r"group\s+by\s+([a-z0-9_,\s]+?)(?=order|limit|$)",
                lowered,
            ):
                referenced.update(t.strip() for t in gm.group(1).split(",") if t.strip())
            for wm in re.finditer(r"([a-z_][a-z0-9_]*)\s*=\s*'", lowered):
                referenced.add(wm.group(1))
            bad = {c for c in referenced if c not in allowed_columns and c not in allowed_tables}
            if bad:
                return False, f"-- BLOCKED: column(s) {sorted(bad)} not in allowed schema"
        return True, ""

    @staticmethod
    def _extract_sql(text: str) -> str:
        """Extract SQL from LLM response (handle markdown fences)."""
        text = text.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            start = 1 if lines[0].startswith("```") else 0
            end = len(lines) - 1
            for i in range(len(lines) - 1, -1, -1):
                if lines[i].strip().startswith("```"):
                    end = i
                    break
            text = "\n".join(lines[start:end])
        return text.strip()

    def _format_schema(self, table: str | None = None) -> str:
        """Format schema information for the LLM prompt."""
        if not self._schema:
            return f"Table: {table or 'unknown'}\n(No schema provided)"

        lines = []
        for tname, info in self._schema.items():
            if table and tname != table:
                continue
            desc = info.get("description", "")
            cols = info.get("columns", [])
            if isinstance(cols, list):
                col_str = "\n  ".join(cols)
            else:
                col_str = "\n  ".join(f"{k} ({v})" for k, v in cols.items())
            lines.append(f"Table: {tname}")
            if desc:
                lines.append(f"Description: {desc}")
            lines.append(f"Columns:\n  {col_str}")

        return "\n".join(lines)

    # ── Semantic path (schema-driven, offline, no LLM key required) ───────

    def _generate_semantic(self, query: str, table: str | None) -> SQLResult:
        """Schema-driven NL→SQL parser.

        Anchors query tokens onto real tables/columns from ``self._schema``,
        derives aggregation, grouping, filters and ordering, and reports a
        confidence score.  Works fully offline — no ``ModelFactory`` needed.
        """
        q = (query or "").lower()
        tables = self._normalize_schema()

        # Reject non-SELECT intent up front.
        for kw in self._dangerous:
            if kw.lower() in q:
                return SQLResult(
                    sql=f"-- BLOCKED: {kw} not allowed in query",
                    natural_query=query,
                    confidence=0.0,
                    validated=False,
                    tables_used=[],
                )

        chosen = self._select_table(tables, q, table)
        agg_func, _agg_word = self._detect_aggregation(q)
        measures = self._select_measures(chosen, q, agg_func)
        dimensions = self._select_dimensions(chosen, q)
        filters = self._extract_filters(chosen, q)
        order, limit = self._detect_order_limit(q)

        select_clause = self._select_clause(measures)
        sql = f"SELECT {select_clause}\nFROM {chosen.name}"
        if filters:
            sql += "\nWHERE " + " AND ".join(filters)
        if dimensions:
            sql += "\nGROUP BY " + ", ".join(dimensions)
        if order and measures not in [("*", None), ("*", "count")]:
            order_col = measures[0][0]
            if order_col == "*":
                order_col = dimensions[0] if dimensions else None
            if order_col:
                sql += f"\nORDER BY {order_col} {order}"
        sql += f"\nLIMIT {limit}"

        safe_sql = self._validate(sql)
        is_valid = not safe_sql.startswith("-- BLOCKED")
        confidence = self._semantic_confidence(
            chosen, tables, measures, dimensions, filters, order, agg_func, bool(table)
        )
        return SQLResult(
            sql=safe_sql,
            natural_query=query,
            confidence=confidence if is_valid else 0.0,
            validated=is_valid,
            tables_used=[chosen.name] if is_valid else [],
        )

    # ── Schema normalization ──────────────────────────────────────────────

    def _normalize_schema(self) -> list[_Table]:
        out: list[_Table] = []
        for tname, info in (self._schema or {}).items():
            info = info or {}
            comment = info.get("description") or info.get("comment") or ""
            cols = self._parse_columns(info.get("columns", []))
            out.append(_Table(name=tname, comment=comment or "", columns=cols))
        return out

    def _parse_columns(self, cols_raw: Any) -> list[_Column]:
        if isinstance(cols_raw, dict):
            return self._parse_columns_dict(cols_raw)
        if isinstance(cols_raw, list):
            return self._parse_columns_list(cols_raw)
        return []

    def _parse_columns_dict(self, cols_raw: dict) -> list[_Column]:
        cols: list[_Column] = []
        for cn, ct in cols_raw.items():
            if isinstance(ct, dict):
                cols.append(
                    self._mk_col(cn, ct.get("type"), ct.get("comment"), ct.get("is_measure"))
                )
            else:
                cols.append(self._mk_col(cn, ct))
        return cols

    def _parse_columns_list(self, cols_raw: list) -> list[_Column]:
        cols: list[_Column] = []
        for c in cols_raw:
            if isinstance(c, str):
                cols.append(self._mk_col(c))
            elif isinstance(c, dict):
                cols.append(
                    self._mk_col(
                        c.get("name") or c.get("column") or "",
                        c.get("type"),
                        c.get("comment") or c.get("description"),
                        c.get("is_measure"),
                    )
                )
        return cols

    @staticmethod
    def _mk_col(name, ctype=None, comment="", is_measure=None) -> _Column:
        ctype = (ctype or "text").lower() if isinstance(ctype, str) else "text"
        if is_measure is None:
            is_measure = ctype in _NUMERIC or any(
                k in (comment or "").lower()
                for k in ("额", "量", "价", "price", "amount", "quantity", "sales", "销售额")
            )
        return _Column(name=name, type=ctype, comment=comment or "", is_measure=bool(is_measure))

    # ── Matching helpers ──────────────────────────────────────────────────

    @staticmethod
    def _surfaces(col: _Column) -> set[str]:
        surfaces = {col.name.lower()}
        if col.comment:
            for term in re.findall(r"[a-z0-9_]+|" + _CJK, col.comment.lower()):
                if len(term) >= 2:
                    surfaces.add(term)
        for part in re.split(r"[_\s]+", col.name.lower()):
            if len(part) >= 2:
                surfaces.add(part)
        return surfaces

    def _col_score(self, col: _Column, q: str) -> int:
        score = 0
        for s in self._surfaces(col):
            if s and s in q:
                score += 2 if s == col.name.lower() else 1
        return score

    # ── Table / aggregation / measure / dimension / filter / order ─────────

    def _select_table(self, tables: list[_Table], q: str, hint: str | None) -> _Table:
        if hint and any(t.name == hint for t in tables):
            return next(t for t in tables if t.name == hint)
        if not tables:
            return _Table(name=hint or "data", columns=[])
        best, best_score = tables[0], -1.0
        for t in tables:
            score = 0.0
            if t.name.lower() in q:
                score += 3
            if t.comment:
                for term in re.findall(r"[a-z0-9_]+|" + _CJK, t.comment.lower()):
                    if len(term) >= 2 and term in q:
                        score += 1
            for c in t.columns:
                score += 0.5 * self._col_score(c, q)
            if score > best_score:
                best, best_score = t, score
        return best

    def _detect_aggregation(self, q: str) -> tuple[str | None, str | None]:
        for word, func in self._ZH_AGG:
            if word in q:
                return func, word
        for word, func in self._EN_AGG.items():
            if re.search(rf"\b{re.escape(word)}\b", q):
                return func, word
        return None, None

    def _select_measures(
        self, table: _Table, q: str, agg_func: str | None
    ) -> list[tuple[str, str | None]]:
        numeric = [c for c in table.columns if c.is_measure or c.type in _NUMERIC]
        if agg_func == "COUNT":
            return [("*", "count")]
        if agg_func is None:
            matched = [c for c in table.columns if self._col_score(c, q) > 0]
            if matched:
                return [(c.name, None) for c in matched[:5]]
            return [("*", None)]
        matched = sorted(
            [c for c in numeric if self._col_score(c, q) > 0],
            key=lambda c: self._col_score(c, q),
            reverse=True,
        )
        if matched:
            col = matched[0]
        elif numeric:
            col = numeric[0]
        else:
            allmatched = [c for c in table.columns if self._col_score(c, q) > 0]
            col = allmatched[0] if allmatched else None
            if col is None:
                return [("*", "count")]
        return [(col.name, agg_func.lower())]

    def _select_dimensions(self, table: _Table, q: str) -> list[str]:
        dims: list[str] = []
        en_markers = r"(?:group by|by|per|each)"
        for m in re.finditer(
            rf"\b{en_markers}\b\s+([a-z0-9_\s]+?)(?=\b(?:where|and|order|limit|with)\b|$)", q
        ):
            phrase = m.group(1).strip()
            for c in table.columns:
                if c.is_measure:
                    continue
                if (
                    any(s in phrase for s in self._surfaces(c) if len(s) >= 2)
                    and c.name not in dims
                ):
                    dims.append(c.name)
        for m in re.finditer(r"按\s*([一-鿿a-z0-9_]+)", q):
            phrase = m.group(1)
            for c in table.columns:
                if c.is_measure:
                    continue
                if (
                    any(s in phrase for s in self._surfaces(c) if len(s) >= 2)
                    and c.name not in dims
                ):
                    dims.append(c.name)
        return dims[:5]

    def _extract_filters(self, table: _Table, q: str) -> list[str]:
        filters: list[str] = []
        for c in table.columns:
            surfaces = [c.name.lower()] + [
                s for s in self._surfaces(c) if len(s) >= 2 and s != c.name.lower()
            ]
            alt = "|".join(re.escape(s) for s in surfaces)
            if not alt:
                continue
            pat_val = r"([一-鿿a-z0-9_\.\-]+)"
            rules = [
                (rf"(?:{alt})\s*(?:=|is|为|:|等于|是)\s*['\"]?{pat_val}['\"]?", "="),
                (
                    rf"(?:{alt})\s*(?:>|greater than|above|超过|大于|高于)\s*['\"]?{pat_val}['\"]?",
                    ">",
                ),
                (
                    rf"(?:{alt})\s*(?:<|less than|below|under|低于|小于)\s*['\"]?{pat_val}['\"]?",
                    "<",
                ),
                (
                    rf"(?:{alt})\s*(?:like|contains|containing|包含|含有|包括)\s*['\"]?{pat_val}['\"]?",
                    "LIKE",
                ),
            ]
            for pat, op in rules:
                m = re.search(pat, q)
                if m:
                    val = m.group(1)
                    filters.append(self._fmt_filter(c, op, val))
                    break
        return filters

    @staticmethod
    def _fmt_filter(col: _Column, op: str, val: str) -> str:
        if col.type in _NUMERIC or re.fullmatch(r"-?\d+(?:\.\d+)?", val):
            return f"{col.name} {op} {val}"
        if op == "LIKE":
            return f"{col.name} LIKE '%{val}%'"
        return f"{col.name} {op} '{val}'"

    @staticmethod
    def _detect_order_limit(q: str) -> tuple[str, int]:
        for pat, direction in [
            (r"\b(?:top|highest|largest|first)\s+(\d+)?", "DESC"),
            (r"\b(?:bottom|lowest|smallest|last)\s+(\d+)?", "ASC"),
            # 中文"前N"、"最高N"、"最大N"、"Top N"
            (r"(?:前|最高|最大|最多的)\s*(\d+)\s*(?:个|条|名|家|位)?", "DESC"),
            (r"(?:最低|最小|倒数|最少的)\s*(\d+)\s*(?:个|条|名|家|位)?", "ASC"),
            # 中文"按...降序/升序"
            (r"按.+?降序", "DESC"),
            (r"按.+?升序", "ASC"),
            (r"由.+?到.+?排序", "ASC"),
            (r"从.+?到.+?排序", "ASC"),
            # 中文"排名/排行"
            (r"排名", "DESC"),
            (r"排行", "DESC"),
        ]:
            m = re.search(pat, q)
            if m:
                # 取数字（如"前10名"）
                num_m = re.search(r"\d+", m.group(0))
                limit = int(num_m.group(0)) if num_m else 10
                return direction, limit
        return "", 100

    @staticmethod
    def _select_clause(measures: list[tuple[str, str | None]]) -> str:
        parts: list[str] = []
        for name, alias in measures:
            if name == "*":
                parts.append("COUNT(*) as count" if alias == "count" else "*")
            elif alias:
                parts.append(f"{alias.upper()}({name}) as {name}_{alias}")
            else:
                parts.append(name)
        return ", ".join(parts)

    def _semantic_confidence(
        self, chosen, tables, measures, dims, filters, order, agg_func, had_hint
    ) -> float:
        score = 0.0
        if tables:
            score += 0.35 if chosen.name != "data" else 0.2
        if measures and measures != [("*", None)]:
            score += 0.30
        if dims:
            score += 0.15
        if filters:
            score += 0.12
        if order:
            score += 0.05
        if not tables:
            score = min(score, 0.4)  # no schema to anchor intent
        return round(min(0.97, max(0.4, score)), 2)
