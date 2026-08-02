"""Gene Registry — 基因注册与版本管理。

基因（Gene）是 GEP 自进化引擎的最小可进化单元：一个基因代表技能
（Skill）的某个可变异片段（prompt 片段、参数块、逻辑块等）。
本模块负责基因的注册、查询、版本管理与 SQLite 持久化。

设计要点：
    - 基因内容按 SHA-256 指纹去重，相同内容自动复用同一 gene_id；
    - 同一基因内容每次注册生成新版本记录，形成版本链；
    - lineage_id 贯穿整条进化链，供 EvolutionAudit 追溯。

用法::

    registry = GeneRegistry()
    gene = registry.register(Gene(
        gene_id="",
        kind=GeneKind.prompt_segment,
        content="请用中文回答",
        source_skill="web_search",
    ))
    history = registry.version_history(gene.gene_id)
"""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = "~/.gleanchwah/data/gep.db"

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS genes (
    gene_id      TEXT    NOT NULL,
    version      INTEGER NOT NULL,
    kind         TEXT    NOT NULL,
    content      TEXT    NOT NULL,
    source_skill TEXT    NOT NULL DEFAULT '',
    lineage_id   TEXT    NOT NULL DEFAULT '',
    metadata     TEXT    NOT NULL DEFAULT '{}',
    created_at   TEXT    NOT NULL,
    PRIMARY KEY (gene_id, version)
);
CREATE INDEX IF NOT EXISTS idx_genes_skill ON genes(source_skill);
CREATE INDEX IF NOT EXISTS idx_genes_lineage ON genes(lineage_id);
"""


class GeneKind(StrEnum):
    """基因类型：技能被拆解后的片段类别。"""

    prompt_segment = "prompt_segment"  # 提示词/指令片段
    parameter = "parameter"  # 参数块（key=value 集合）
    logic_block = "logic_block"  # 逻辑块（描述性规则/步骤）
    description = "description"  # 技能描述片段
    metadata = "metadata"  # 其他元数据基因


@dataclass
class Gene:
    """基因：技能的可进化最小单元。

    属性：
        gene_id: 基因唯一标识（内容指纹，注册时可留空由注册表生成）。
        kind: 基因类型（prompt 片段 / 参数 / 逻辑块等）。
        content: 基因内容文本。
        source_skill: 来源技能名。
        version: 版本号（同 gene_id 下自增）。
        lineage_id: 进化链标识（同一技能演化出的基因共享）。
        metadata: 附加元数据（如拆解位置、权重等）。
        created_at: 创建时间（UTC ISO 字符串）。
    """

    gene_id: str
    kind: GeneKind
    content: str
    source_skill: str = ""
    version: int = 1
    lineage_id: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""

    def fingerprint(self) -> str:
        """计算基因内容指纹（种类 + 内容的 SHA-256 前 16 位）。"""
        raw = f"{self.kind.value}:{self.content}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


class GeneRegistry:
    """基因注册表：基因的 CRUD 与版本管理（线程安全）。

    每个 gene_id 对应一条版本链；register() 会自动分配 gene_id
    （若为空）与递增版本号，并持久化到 SQLite。
    """

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self._lock = threading.Lock()
        self._db_path = Path(db_path).expanduser()
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA_SQL)
        self._conn.commit()

    # ── 注册 ─────────────────────────────────────────────────────────────

    def register(self, gene: Gene) -> Gene:
        """注册基因：分配 gene_id / lineage_id，写入新版本记录。

        若 gene.gene_id 为空，按内容指纹生成；若指纹已存在则复用，
        版本号在该 gene_id 已有最大版本基础上 +1。
        返回填充完整字段后的 Gene。
        """
        with self._lock:
            gene_id = gene.gene_id or gene.fingerprint()
            row = self._conn.execute(
                "SELECT MAX(version) AS v, lineage_id FROM genes WHERE gene_id = ?",
                (gene_id,),
            ).fetchone()
            if row and row["v"] is not None:
                version = int(row["v"]) + 1
                lineage_id = gene.lineage_id or row["lineage_id"] or gene_id
            else:
                version = int(str(gene.version).split(".")[0]) if gene.version else 1
                lineage_id = gene.lineage_id or gene_id

            created_at = gene.created_at or datetime.now(UTC).isoformat()
            stored = Gene(
                gene_id=gene_id,
                kind=gene.kind,
                content=gene.content,
                source_skill=gene.source_skill,
                version=version,
                lineage_id=lineage_id,
                metadata=dict(gene.metadata),
                created_at=created_at,
            )
            self._conn.execute(
                "INSERT OR REPLACE INTO genes "
                "(gene_id, version, kind, content, source_skill, lineage_id, metadata, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    stored.gene_id,
                    stored.version,
                    stored.kind.value if hasattr(stored.kind, "value") else stored.kind,
                    stored.content,
                    stored.source_skill,
                    stored.lineage_id,
                    json.dumps(stored.metadata, ensure_ascii=False),
                    stored.created_at,
                ),
            )
            self._conn.commit()
            logger.debug(
                "Registered gene %s v%d (kind=%s, skill=%s)",
                stored.gene_id,
                stored.version,
                stored.kind.value if hasattr(stored.kind, "value") else stored.kind,
                stored.source_skill,
            )
            return stored

    # ── 查询 ─────────────────────────────────────────────────────────────

    def get(self, gene_id: str, version: int | None = None) -> Gene | None:
        """按 gene_id 查询基因；version 为空时返回最新版本。"""
        with self._lock:
            if version is None:
                row = self._conn.execute(
                    "SELECT * FROM genes WHERE gene_id = ? ORDER BY version DESC LIMIT 1",
                    (gene_id,),
                ).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT * FROM genes WHERE gene_id = ? AND version = ?",
                    (gene_id, version),
                ).fetchone()
            return self._row_to_gene(row) if row else None

    def list_by_skill(self, source_skill: str) -> list[Gene]:
        """列出某来源技能的最新版基因集合（每个 gene_id 一条）。"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT g.* FROM genes g "
                "JOIN (SELECT gene_id, MAX(version) AS mv FROM genes "
                "      WHERE source_skill = ? GROUP BY gene_id) latest "
                "ON g.gene_id = latest.gene_id AND g.version = latest.mv",
                (source_skill,),
            ).fetchall()
            return [self._row_to_gene(r) for r in rows]

    def list_by_lineage(self, lineage_id: str) -> list[Gene]:
        """列出某进化链下的全部基因版本记录（按时间排序）。"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM genes WHERE lineage_id = ? ORDER BY created_at, version",
                (lineage_id,),
            ).fetchall()
            return [self._row_to_gene(r) for r in rows]

    def version_history(self, gene_id: str) -> list[Gene]:
        """返回某基因的全部版本（升序）。"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM genes WHERE gene_id = ? ORDER BY version",
                (gene_id,),
            ).fetchall()
            return [self._row_to_gene(r) for r in rows]

    def delete(self, gene_id: str) -> int:
        """删除某基因的全部版本，返回删除行数。"""
        with self._lock:
            cur = self._conn.execute("DELETE FROM genes WHERE gene_id = ?", (gene_id,))
            self._conn.commit()
            return cur.rowcount

    def close(self) -> None:
        """关闭数据库连接。"""
        with self._lock:
            if self._conn:
                self._conn.close()

    # ── 内部 ─────────────────────────────────────────────────────────────

    @staticmethod
    def _row_to_gene(row: sqlite3.Row) -> Gene:
        return Gene(
            gene_id=row["gene_id"],
            kind=GeneKind(row["kind"]),
            content=row["content"],
            source_skill=row["source_skill"],
            version=row["version"],
            lineage_id=row["lineage_id"],
            metadata=json.loads(row["metadata"] or "{}"),
            created_at=row["created_at"],
        )
