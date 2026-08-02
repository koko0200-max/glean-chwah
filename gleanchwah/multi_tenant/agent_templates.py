"""Agent template system — preset configurations, one-click clone.

Templates are predefined Agent configs that users can clone into their
own workspace.  Supports:
  - Built-in templates (shipped with GleanChwah)
  - Org-custom templates (created by org admins)
  - User-custom templates (personal presets)

Usage::

    from gleanchwah.multi_tenant.agent_templates import AgentTemplateManager
    atm = AgentTemplateManager(org_id=1)

    # List built-in templates
    for t in atm.list_builtin():
        print(t["name"], t["description"])

    # Clone a template for a user
    agent_id = atm.clone("supply-chain-analyst", user_id=42, agent_manager)
"""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_TEMPLATE_DB = Path("~/.gleanchwah/data/agent_templates.db")

# ── Built-in templates ──────────────────────────────────────────────────

BUILTIN_TEMPLATES = [
    {
        "name": "supply-chain-analyst",
        "display_name": "供应链分析师",
        "description": "分析缺货、运费、呆滞料，生成周报和预警",
        "model_provider": "deepseek",
        "model": "deepseek-chat",
        "system_prompt": "你是供应链数据分析专家，擅长缺货分析、运费优化、呆滞料跟踪。输出结构化报告，附带图表。",
        "skills": ["db-query", "data-table", "chart-gen", "web-search"],
        "kit": "supply_chain",
        "temperature": 0.3,
        "max_tokens": 4096,
    },
    {
        "name": "report-writer",
        "display_name": "报表撰写师",
        "description": "快速生成周报、月报、专项分析报告",
        "model_provider": "deepseek",
        "model": "deepseek-chat",
        "system_prompt": "你是专业报表撰写师，擅长结构化报告、数据分析解读、结论提炼。",
        "skills": ["doc-processing", "data-table", "chart-gen", "translate"],
        "kit": "pm",
        "temperature": 0.5,
        "max_tokens": 8192,
    },
    {
        "name": "code-assistant",
        "display_name": "代码助手",
        "description": "代码生成、审查、重构、调试",
        "model_provider": "deepseek",
        "model": "deepseek-chat",
        "system_prompt": "你是资深软件工程师，擅长 Python/TypeScript/SQL。输出可直接运行的代码，附带注释和测试。",
        "skills": ["code-execution", "file-operations", "regex-tool", "db-query"],
        "kit": "developer",
        "temperature": 0.2,
        "max_tokens": 4096,
    },
    {
        "name": "data-scientist",
        "display_name": "数据科学家",
        "description": "统计分析、机器学习、数据可视化",
        "model_provider": "deepseek",
        "model": "deepseek-chat",
        "system_prompt": "你是数据科学家，擅长统计分析、机器学习、数据可视化。使用 pandas/numpy/matplotlib。",
        "skills": ["db-query", "data-table", "chart-gen", "code-execution"],
        "kit": "data_analyst",
        "temperature": 0.2,
        "max_tokens": 4096,
    },
    {
        "name": "general-assistant",
        "display_name": "通用助手",
        "description": "日常办公、问答、翻译、搜索",
        "model_provider": "deepseek",
        "model": "deepseek-chat",
        "system_prompt": "你是通用 AI 助手，帮助用户完成日常任务。",
        "skills": ["web-search", "translate", "weather", "calculator", "notes"],
        "kit": "operator",
        "temperature": 0.7,
        "max_tokens": 2048,
    },
    {
        "name": "doc-engineer",
        "display_name": "文档工程师",
        "description": "技术文档撰写、API 文档、知识库维护",
        "model_provider": "deepseek",
        "model": "deepseek-chat",
        "system_prompt": "你是技术文档工程师，擅长 API 文档、用户手册、知识库维护。",
        "skills": ["doc-processing", "translate", "markdown-render", "web-search"],
        "kit": "doc_engineer",
        "temperature": 0.4,
        "max_tokens": 4096,
    },
]


class AgentTemplateManager:
    """Manages agent templates — built-in, org, and user presets."""

    def __init__(self, org_id: int = 1, db_path: str | Path = DEFAULT_TEMPLATE_DB) -> None:
        self.org_id = org_id
        self._db_path = Path(db_path).expanduser()
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None
        self._init_db()
        self._seed_builtins()

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode=WAL")
        return self._conn

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    # ── Schema ──────────────────────────────────────────────────────────

    def _init_db(self) -> None:
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS agent_templates (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                name            TEXT NOT NULL,
                org_id          INTEGER NOT NULL DEFAULT 0,
                creator_id      INTEGER,
                display_name    TEXT NOT NULL,
                description     TEXT NOT NULL DEFAULT '',
                model_provider  TEXT NOT NULL DEFAULT 'deepseek',
                model           TEXT NOT NULL DEFAULT 'deepseek-chat',
                system_prompt   TEXT NOT NULL DEFAULT '',
                skills_json     TEXT NOT NULL DEFAULT '[]',
                kit             TEXT DEFAULT '',
                temperature     REAL DEFAULT 0.3,
                max_tokens      INTEGER DEFAULT 4096,
                scope           TEXT NOT NULL DEFAULT 'builtin',
                installs        INTEGER NOT NULL DEFAULT 0,
                created_at      TEXT NOT NULL DEFAULT (datetime('now')),
                UNIQUE(name, org_id, scope)
            );
        """)
        self.conn.commit()

    def _seed_builtins(self) -> None:
        for tpl in BUILTIN_TEMPLATES:
            self.conn.execute(
                """INSERT OR IGNORE INTO agent_templates
                   (name, org_id, display_name, description, model_provider, model,
                    system_prompt, skills_json, kit, temperature, max_tokens, scope)
                   VALUES (?, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'builtin')""",
                (
                    tpl["name"],
                    tpl["display_name"],
                    tpl["description"],
                    tpl["model_provider"],
                    tpl["model"],
                    tpl["system_prompt"],
                    json.dumps(tpl["skills"]),
                    tpl["kit"],
                    tpl["temperature"],
                    tpl["max_tokens"],
                ),
            )
        self.conn.commit()

    # ── List ────────────────────────────────────────────────────────────

    def list_builtin(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM agent_templates WHERE scope = 'builtin' ORDER BY name"
        ).fetchall()
        return [_row_to_template(r) for r in rows]

    def list_org(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM agent_templates WHERE scope = 'org' AND org_id = ? ORDER BY name",
            (self.org_id,),
        ).fetchall()
        return [_row_to_template(r) for r in rows]

    def list_by_user(self, user_id: int) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM agent_templates WHERE scope = 'user' AND creator_id = ? ORDER BY name",
            (user_id,),
        ).fetchall()
        return [_row_to_template(r) for r in rows]

    def search(self, query: str = "", scope: str = "all", limit: int = 20) -> list[dict[str, Any]]:
        where = ["1=1"]
        params: list[Any] = []
        if scope != "all":
            where.append("scope = ?")
            params.append(scope)
        else:
            where.append(
                "(scope = 'builtin' OR (scope = 'org' AND org_id = ?) OR (scope = 'user'))"
            )
            params.append(self.org_id)
        if query:
            where.append("(name LIKE ? OR display_name LIKE ? OR description LIKE ?)")
            like = f"%{query}%"
            params.extend([like, like, like])
        rows = self.conn.execute(
            f"SELECT * FROM agent_templates WHERE {' AND '.join(where)} ORDER BY installs DESC LIMIT ?",
            tuple(params) + (limit,),
        ).fetchall()
        return [_row_to_template(r) for r in rows]

    # ── Clone / Install ─────────────────────────────────────────────────

    def clone(
        self, template_name: str, user_id: int, scope: str = "builtin", agent_manager: Any = None
    ) -> dict[str, Any] | None:
        """Clone a template for a user.  Returns the template dict."""
        row = self.conn.execute(
            "SELECT * FROM agent_templates WHERE name = ? AND scope = ? AND "
            "(org_id = 0 OR org_id = ?)",
            (template_name, scope, self.org_id),
        ).fetchone()
        if row is None:
            return None

        tpl = _row_to_template(row)

        # Increment install count
        self.conn.execute(
            "UPDATE agent_templates SET installs = installs + 1 WHERE id = ?",
            (row["id"],),
        )
        self.conn.commit()

        # Register in AgentManager if provided
        if agent_manager:
            from gleanchwah.types import AgentConfig

            try:
                agent_manager.register(
                    AgentConfig(
                        id=f"{template_name}-{user_id}",
                        name=tpl["display_name"],
                        model_provider=tpl["model_provider"],
                        model=tpl["model"],
                        system_prompt=tpl["system_prompt"],
                        skills=tpl.get("skills", []),
                        temperature=tpl.get("temperature", 0.3),
                        max_tokens=tpl.get("max_tokens", 4096),
                    )
                )
            except Exception as _exc:
                logger.debug("Agent '%s' already exists for user %d", template_name, user_id)

        logger.info("User %d cloned template '%s'", user_id, template_name)
        return tpl

    # ── Create custom template ──────────────────────────────────────────

    def create_custom(self, creator_id: int, scope: str, **fields) -> dict[str, Any]:
        """Create an org or user custom template."""
        self.conn.execute(
            """INSERT INTO agent_templates
               (name, org_id, creator_id, display_name, description, model_provider, model,
                system_prompt, skills_json, kit, temperature, max_tokens, scope)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                fields.get("name", ""),
                self.org_id if scope == "org" else 0,
                creator_id,
                fields.get("display_name", ""),
                fields.get("description", ""),
                fields.get("model_provider", "deepseek"),
                fields.get("model", "deepseek-chat"),
                fields.get("system_prompt", ""),
                json.dumps(fields.get("skills", [])),
                fields.get("kit", ""),
                fields.get("temperature", 0.3),
                fields.get("max_tokens", 4096),
                scope,
            ),
        )
        self.conn.commit()
        return fields

    # ── Stats ───────────────────────────────────────────────────────────

    @property
    def stats(self) -> dict[str, Any]:
        builtin = self.conn.execute(
            "SELECT COUNT(*) FROM agent_templates WHERE scope = 'builtin'"
        ).fetchone()[0]
        org = self.conn.execute(
            "SELECT COUNT(*) FROM agent_templates WHERE scope = 'org' AND org_id = ?",
            (self.org_id,),
        ).fetchone()[0]
        total_installs = (
            self.conn.execute("SELECT SUM(installs) FROM agent_templates").fetchone()[0] or 0
        )
        return {"builtin": builtin, "org_custom": org, "total_installs": total_installs}


def _row_to_template(row: sqlite3.Row) -> dict[str, Any]:
    skills = json.loads(row["skills_json"]) if row["skills_json"] else []
    return {
        "id": row["id"],
        "name": row["name"],
        "display_name": row["display_name"],
        "description": row["description"],
        "model_provider": row["model_provider"],
        "model": row["model"],
        "system_prompt": row["system_prompt"],
        "skills": skills,
        "kit": row["kit"],
        "temperature": row["temperature"],
        "max_tokens": row["max_tokens"],
        "scope": row["scope"],
        "installs": row["installs"],
    }
