"""Evolution Audit — 进化审计：完整 lineage 追溯。

记录每一次进化事件的完整链路：
    父代胶囊 → 变异策略 → 子代变异体 → 适应度变化 → 门控结果 → 时间戳

审计记录持久化到 SQLite（与基因共用 gep.db），支持：
    - 查询某技能的完整进化史（按时间排序）；
    - 查询某条进化链（lineage_id）的全部事件；
    - 统计某技能的代际进展与适应度变化趋势。

用法::

    audit = EvolutionAudit()
    audit.record(event)
    history = audit.skill_history("web_search")
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gleanchwah.learning.gep.fitness_evaluator import FitnessScore
from gleanchwah.learning.gep.gene_registry import DEFAULT_DB_PATH
from gleanchwah.learning.gep.mutation_engine import Variant

logger = logging.getLogger(__name__)

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS evolution_events (
    event_id          TEXT PRIMARY KEY,
    skill_name        TEXT NOT NULL,
    lineage_id        TEXT NOT NULL DEFAULT '',
    generation        INTEGER NOT NULL DEFAULT 0,
    parent_capsule_id TEXT NOT NULL DEFAULT '',
    child_capsule_id  TEXT NOT NULL DEFAULT '',
    mutation_strategy TEXT NOT NULL DEFAULT '',
    mutation_detail   TEXT NOT NULL DEFAULT '',
    parent_fitness    REAL,
    child_fitness     REAL,
    fitness_breakdown TEXT NOT NULL DEFAULT '{}',
    gate_passed       INTEGER,
    gate_reason       TEXT NOT NULL DEFAULT '',
    created_at        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_skill ON evolution_events(skill_name);
CREATE INDEX IF NOT EXISTS idx_events_lineage ON evolution_events(lineage_id);
"""


@dataclass
class EvolutionEvent:
    """一次进化事件的完整记录。

    属性：
        event_id: 事件唯一标识（UUID）。
        skill_name: 目标技能名。
        lineage_id: 进化链标识。
        generation: 子代胶囊的代际。
        parent_capsule_id / child_capsule_id: 父代与子代胶囊标识。
        mutation_strategy: 变异策略（空串表示初代注册事件）。
        mutation_detail: 变异细节说明。
        parent_fitness / child_fitness: 父代与子代适应度总分（可空）。
        fitness_breakdown: 子代适应度各维度明细。
        gate_passed: NudgeBridge 门控结果（True/False/None=未门控）。
        gate_reason: 门控说明。
        created_at: 事件时间（UTC ISO 字符串）。
    """

    event_id: str = ""
    skill_name: str = ""
    lineage_id: str = ""
    generation: int = 0
    parent_capsule_id: str = ""
    child_capsule_id: str = ""
    mutation_strategy: str = ""
    mutation_detail: str = ""
    parent_fitness: float | None = None
    child_fitness: float | None = None
    fitness_breakdown: dict[str, float] = field(default_factory=dict)
    gate_passed: bool | None = None
    gate_reason: str = ""
    created_at: str = ""


class EvolutionAudit:
    """进化审计器：记录与查询完整进化 lineage（线程安全）。"""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self._lock = threading.Lock()
        self._db_path = Path(db_path).expanduser()
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA_SQL)
        self._conn.commit()

    # ── 记录 ─────────────────────────────────────────────────────────────

    def record(self, event: EvolutionEvent) -> EvolutionEvent:
        """记录一条进化事件，返回填充 event_id / created_at 后的事件。"""
        with self._lock:
            event.event_id = event.event_id or uuid.uuid4().hex[:16]
            event.created_at = event.created_at or datetime.now(UTC).isoformat()
            self._conn.execute(
                "INSERT INTO evolution_events ("
                "event_id, skill_name, lineage_id, generation, "
                "parent_capsule_id, child_capsule_id, mutation_strategy, mutation_detail, "
                "parent_fitness, child_fitness, fitness_breakdown, gate_passed, gate_reason, created_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    event.event_id,
                    event.skill_name,
                    event.lineage_id,
                    event.generation,
                    event.parent_capsule_id,
                    event.child_capsule_id,
                    event.mutation_strategy,
                    event.mutation_detail,
                    event.parent_fitness,
                    event.child_fitness,
                    json.dumps(event.fitness_breakdown, ensure_ascii=False),
                    None if event.gate_passed is None else int(event.gate_passed),
                    event.gate_reason,
                    event.created_at,
                ),
            )
            self._conn.commit()
            logger.debug(
                "Audit event %s: skill=%s gen=%d strategy=%s gate=%s",
                event.event_id,
                event.skill_name,
                event.generation,
                event.mutation_strategy,
                event.gate_passed,
            )
            return event

    def record_mutation(
        self,
        variant: Variant,
        fitness: FitnessScore,
        parent_fitness: float | None = None,
        gate_passed: bool | None = None,
        gate_reason: str = "",
        lineage_id: str = "",
    ) -> EvolutionEvent:
        """便捷方法：从变异体 + 适应度直接构造并记录进化事件。"""
        capsule = variant.capsule
        return self.record(
            EvolutionEvent(
                skill_name=capsule.skill_name,
                lineage_id=lineage_id or self._derive_lineage(capsule),
                generation=capsule.generation,
                parent_capsule_id=variant.parent_capsule_id,
                child_capsule_id=capsule.capsule_id,
                mutation_strategy=variant.strategy.value,
                mutation_detail=variant.mutation_detail,
                parent_fitness=parent_fitness,
                child_fitness=fitness.total,
                fitness_breakdown=dict(fitness.dimensions),
                gate_passed=gate_passed,
                gate_reason=gate_reason,
            )
        )

    # ── 查询 ─────────────────────────────────────────────────────────────

    def skill_history(self, skill_name: str) -> list[EvolutionEvent]:
        """查询某技能的完整进化史（按时间升序）。"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM evolution_events WHERE skill_name = ? ORDER BY created_at, generation",
                (skill_name,),
            ).fetchall()
            return [self._row_to_event(r) for r in rows]

    def lineage_history(self, lineage_id: str) -> list[EvolutionEvent]:
        """查询某条进化链的全部事件（按时间升序）。"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM evolution_events WHERE lineage_id = ? ORDER BY created_at, generation",
                (lineage_id,),
            ).fetchall()
            return [self._row_to_event(r) for r in rows]

    def latest_generation(self, skill_name: str) -> int:
        """返回某技能当前已记录的最高代际（无记录返回 -1）。"""
        with self._lock:
            row = self._conn.execute(
                "SELECT MAX(generation) AS g FROM evolution_events WHERE skill_name = ?",
                (skill_name,),
            ).fetchone()
            return int(row["g"]) if row and row["g"] is not None else -1

    def fitness_trend(self, skill_name: str) -> list[tuple[int, float]]:
        """返回某技能各代际的子代适应度总分序列 [(generation, fitness)]。"""
        return [
            (e.generation, e.child_fitness)
            for e in self.skill_history(skill_name)
            if e.child_fitness is not None
        ]

    def close(self) -> None:
        """关闭数据库连接。"""
        with self._lock:
            if self._conn:
                self._conn.close()

    # ── 内部 ─────────────────────────────────────────────────────────────

    @staticmethod
    def _derive_lineage(capsule: Any) -> str:
        """从胶囊基因推导 lineage_id（取第一个基因的 lineage）。"""
        for g in capsule.genes:
            if g.lineage_id:
                return g.lineage_id
        return capsule.skill_name

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> EvolutionEvent:
        return EvolutionEvent(
            event_id=row["event_id"],
            skill_name=row["skill_name"],
            lineage_id=row["lineage_id"],
            generation=row["generation"],
            parent_capsule_id=row["parent_capsule_id"],
            child_capsule_id=row["child_capsule_id"],
            mutation_strategy=row["mutation_strategy"],
            mutation_detail=row["mutation_detail"],
            parent_fitness=row["parent_fitness"],
            child_fitness=row["child_fitness"],
            fitness_breakdown=json.loads(row["fitness_breakdown"] or "{}"),
            gate_passed=None if row["gate_passed"] is None else bool(row["gate_passed"]),
            gate_reason=row["gate_reason"],
            created_at=row["created_at"],
        )
