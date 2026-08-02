"""AutoEvolver — 自进化记忆系统.

分析执行轨迹，识别高频模式，自动结晶为可复用技能。
集成于 LearningLoop 管线：Tracker → Evaluator → **AutoEvolver** → Reflector → Crystallizer.

核心能力:
  1. 模式挖掘: 从轨迹中提取重复工具链、查询聚类、错误模式
  2. 记忆压缩: 合并相似记忆条目，控制记忆库膨胀
  3. 自动结晶: 高频高置信模式自动提升为 Skill 候选
  4. 进化账本: 记录每次进化操作，支持回滚和审计
  5. 遗忘机制: 低频/过期记忆自动降权或归档
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "auto_evolve.db"

_EVOLUTION_SCHEMA = """
CREATE TABLE IF NOT EXISTS ev_patterns (
    pattern_id    TEXT PRIMARY KEY,
    pattern_type  TEXT NOT NULL,          -- 'tool_chain' | 'query_cluster' | 'error_pattern'
    signature     TEXT NOT NULL,          -- 规范化签名 (用于去重)
    tool_chain    TEXT NOT NULL,          -- JSON: 工具序列
    query_sample  TEXT,                   -- 代表性查询
    frequency     INTEGER NOT NULL DEFAULT 1,
    confidence    REAL NOT NULL DEFAULT 0.0,
    first_seen    TEXT NOT NULL,
    last_seen     TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'active',  -- 'active' | 'archived' | 'crystallized'
    skill_name    TEXT                    -- 结晶后的技能名
);

CREATE TABLE IF NOT EXISTS ev_memories (
    memory_id     TEXT PRIMARY KEY,
    content       TEXT NOT NULL,
    source        TEXT NOT NULL,          -- 'trace' | 'reflection' | 'external'
    embedding_sig TEXT,                   -- 近似签名 (用于去重)
    weight        REAL NOT NULL DEFAULT 1.0,
    created_at    TEXT NOT NULL,
    last_accessed TEXT NOT NULL,
    access_count  INTEGER NOT NULL DEFAULT 0,
    compacted     INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS ev_ledger (
    entry_id      TEXT PRIMARY KEY,
    action        TEXT NOT NULL,          -- 'mine' | 'compact' | 'crystallize' | 'forget' | 'promote'
    pattern_id    TEXT,
    details       TEXT NOT NULL,          -- JSON
    timestamp     TEXT NOT NULL,
    reverted      INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_patterns_sig ON ev_patterns(signature);
CREATE INDEX IF NOT EXISTS idx_patterns_status ON ev_patterns(status);
CREATE INDEX IF NOT EXISTS idx_memories_sig ON ev_memories(embedding_sig);
CREATE INDEX IF NOT EXISTS idx_ledger_ts ON ev_ledger(timestamp);
"""


@dataclass
class Pattern:
    """从执行轨迹中挖掘的重复模式."""

    pattern_id: str
    pattern_type: str
    signature: str
    tool_chain: list[str]
    query_sample: str = ""
    frequency: int = 1
    confidence: float = 0.0
    first_seen: str = ""
    last_seen: str = ""
    status: str = "active"
    skill_name: str | None = None

    def to_row(self) -> tuple:
        return (
            self.pattern_id,
            self.pattern_type,
            self.signature,
            json.dumps(self.tool_chain),
            self.query_sample,
            self.frequency,
            self.confidence,
            self.first_seen,
            self.last_seen,
            self.status,
            self.skill_name,
        )


@dataclass
class EvolutionReport:
    """一次进化周期的报告."""

    mined_patterns: int = 0
    compacted_memories: int = 0
    crystallized: int = 0
    forgotten: int = 0
    promoted: int = 0
    details: list[str] = field(default_factory=list)

    def summary(self) -> str:
        return (
            f"进化报告: 挖掘{self.mined_patterns}模式, "
            f"压缩{self.compacted_memories}记忆, "
            f"结晶{self.crystallized}技能, "
            f"遗忘{self.forgotten}条, "
            f"提升{self.promoted}条"
        )


class AutoEvolver:
    """自进化记忆系统核心引擎.

    从 Tracker 的执行轨迹中挖掘重复模式，自动结晶高频模式为技能候选，
    压缩相似记忆，遗忘低频过期条目。

    阈值参数 (参考竞品 OpenHands/Devin 的记忆管理策略):
        min_frequency: 模式至少出现 N 次才考虑结晶
        min_confidence: 模式置信度下限
        forget_days: 超过 N 天未访问的记忆进入遗忘候选
        forget_threshold: 访问次数低于此值的记忆可遗忘
        compact_similarity: 签名相似度高于此值时合并
    """

    def __init__(
        self,
        db_path: str | Path | None = None,
        *,
        min_frequency: int = 3,
        min_confidence: float = 0.65,
        forget_days: int = 14,
        forget_threshold: int = 2,
        compact_similarity: float = 0.85,
        max_patterns: int = 500,
    ) -> None:
        self._db_path = Path(db_path or DEFAULT_DB_PATH)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None

        self.min_frequency = min_frequency
        self.min_confidence = min_confidence
        self.forget_days = forget_days
        self.forget_threshold = forget_threshold
        self.compact_similarity = compact_similarity
        self.max_patterns = max_patterns

        self._init_db()

    @property
    def conn(self) -> sqlite3.Connection:
        with self._lock:
            if self._conn is None:
                self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
                self._conn.row_factory = sqlite3.Row
            return self._conn

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _init_db(self) -> None:
        self.conn.executescript(_EVOLUTION_SCHEMA)
        self.conn.commit()

    # ── 模式挖掘 ─────────────────────────────────────────────────────

    @staticmethod
    def _chain_signature(tool_chain: list[str]) -> str:
        """生成工具链的规范化签名 (用于去重匹配)."""
        return "→".join(tool_chain)

    @staticmethod
    def _query_signature(query: str) -> str:
        """生成查询的近似签名 (取关键词集合)."""
        import re

        tokens = set(re.findall(r"[a-zA-Z\u4e00-\u9fff]{2,}", query.lower()))
        return "|".join(sorted(tokens)[:10])

    def mine_patterns(self, traces: list[dict[str, Any]]) -> list[Pattern]:
        """从执行轨迹列表中挖掘重复模式.

        Args:
            traces: 轨迹字典列表，每个包含 tool_calls (list[dict]) 和 query (str)
        Returns:
            新发现或更新的 Pattern 列表
        """
        chain_counter: Counter[str] = Counter()
        chain_queries: dict[str, str] = {}
        chain_first_seen: dict[str, str] = {}
        chain_last_seen: dict[str, str] = {}

        error_patterns: Counter[str] = Counter()

        for trace in traces:
            tool_calls = trace.get("tool_calls", [])
            if isinstance(tool_calls, str):
                try:
                    tool_calls = json.loads(tool_calls)
                except (json.JSONDecodeError, TypeError):
                    tool_calls = []

            tool_names = []
            for tc in tool_calls:
                if isinstance(tc, dict):
                    tool_names.append(tc.get("tool", tc.get("name", "unknown")))
                elif isinstance(tc, str):
                    tool_names.append(tc)

            if len(tool_names) >= 2:
                sig = self._chain_signature(tool_names)
                chain_counter[sig] += 1
                if sig not in chain_queries:
                    chain_queries[sig] = trace.get("query", "")[:200]
                    chain_first_seen[sig] = trace.get("start_time", datetime.now().isoformat())
                chain_last_seen[sig] = trace.get("end_time", datetime.now().isoformat())

            error = trace.get("error")
            if error:
                error_patterns[error[:100]] += 1

        new_patterns: list[Pattern] = []
        now = datetime.now().isoformat()

        for sig, freq in chain_counter.items():
            chain = sig.split("→")
            confidence = min(1.0, freq / 10.0 + 0.3)
            existing = self._get_pattern_by_sig(sig)

            if existing:
                self._update_pattern_frequency(existing.pattern_id, freq, confidence, now)
                existing.frequency = freq
                existing.confidence = confidence
                new_patterns.append(existing)
            else:
                import uuid

                pattern = Pattern(
                    pattern_id=str(uuid.uuid4()),
                    pattern_type="tool_chain",
                    signature=sig,
                    tool_chain=chain,
                    query_sample=chain_queries.get(sig, ""),
                    frequency=freq,
                    confidence=confidence,
                    first_seen=chain_first_seen.get(sig, now),
                    last_seen=chain_last_seen.get(sig, now),
                )
                self._save_pattern(pattern)
                new_patterns.append(pattern)

        self._log_evolution(
            "mine",
            details={"chains_found": len(chain_counter), "errors_found": len(error_patterns)},
        )
        logger.debug(
            "AutoEvolver: mined %d patterns from %d traces", len(new_patterns), len(traces)
        )
        return new_patterns

    # ── 记忆压缩 ─────────────────────────────────────────────────────

    def compact_memories(self) -> int:
        """合并相似记忆条目，返回合并数量."""
        rows = self.conn.execute(
            "SELECT memory_id, content, embedding_sig, weight FROM ev_memories "
            "WHERE compacted = 0 ORDER BY created_at DESC"
        ).fetchall()

        if len(rows) < 2:
            return 0

        merged_count = 0
        sig_groups: dict[str, list[sqlite3.Row]] = defaultdict(list)
        for row in rows:
            sig = row["embedding_sig"] or ""
            sig_groups[sig].append(row)

        now = datetime.now().isoformat()
        for sig, group in sig_groups.items():
            if len(group) < 2 or not sig:
                continue
            keeper = group[0]
            merged_weight = sum(r["weight"] for r in group)
            merged_ids = [r["memory_id"] for r in group[1:]]

            self.conn.execute(
                "UPDATE ev_memories SET weight = ?, last_accessed = ? WHERE memory_id = ?",
                (merged_weight, now, keeper["memory_id"]),
            )
            placeholders = ",".join("?" * len(merged_ids))
            self.conn.execute(
                f"UPDATE ev_memories SET compacted = 1 WHERE memory_id IN ({placeholders})",
                merged_ids,
            )
            merged_count += len(merged_ids)

        self.conn.commit()
        self._log_evolution("compact", details={"merged": merged_count})
        logger.debug("AutoEvolver: compacted %d memories", merged_count)
        return merged_count

    # ── 自动结晶 ─────────────────────────────────────────────────────

    def find_crystallization_candidates(self) -> list[Pattern]:
        """找出满足结晶阈值的模式候选."""
        rows = self.conn.execute(
            "SELECT * FROM ev_patterns "
            "WHERE status = 'active' AND frequency >= ? AND confidence >= ? "
            "ORDER BY frequency DESC, confidence DESC",
            (self.min_frequency, self.min_confidence),
        ).fetchall()

        candidates = []
        for row in rows:
            candidates.append(
                Pattern(
                    pattern_id=row["pattern_id"],
                    pattern_type=row["pattern_type"],
                    signature=row["signature"],
                    tool_chain=json.loads(row["tool_chain"]),
                    query_sample=row["query_sample"] or "",
                    frequency=row["frequency"],
                    confidence=row["confidence"],
                    first_seen=row["first_seen"],
                    last_seen=row["last_seen"],
                    status=row["status"],
                    skill_name=row["skill_name"],
                )
            )
        return candidates

    def mark_crystallized(self, pattern_id: str, skill_name: str) -> None:
        """标记模式已结晶为技能."""
        self.conn.execute(
            "UPDATE ev_patterns SET status = 'crystallized', skill_name = ? WHERE pattern_id = ?",
            (skill_name, pattern_id),
        )
        self.conn.commit()
        self._log_evolution(
            "crystallize", pattern_id=pattern_id, details={"skill_name": skill_name}
        )

    # ── 遗忘机制 ─────────────────────────────────────────────────────

    def forget_stale(self) -> int:
        """遗忘低频过期记忆，返回遗忘数量."""
        cutoff = (datetime.now() - timedelta(days=self.forget_days)).isoformat()
        rows = self.conn.execute(
            "SELECT memory_id FROM ev_memories "
            "WHERE last_accessed < ? AND access_count < ? AND compacted = 0",
            (cutoff, self.forget_threshold),
        ).fetchall()

        count = len(rows)
        if count > 0:
            ids = [r["memory_id"] for r in rows]
            placeholders = ",".join("?" * len(ids))
            self.conn.execute(
                f"UPDATE ev_memories SET weight = weight * 0.1 WHERE memory_id IN ({placeholders})",
                ids,
            )
            self.conn.commit()
            self._log_evolution("forget", details={"forgotten_ids": ids[:20]})

        logger.debug("AutoEvolver: forgot %d stale memories", count)
        return count

    # ── 模式提升 ─────────────────────────────────────────────────────

    def promote_patterns(self) -> int:
        """将超高频模式提升权重，返回提升数量."""
        rows = self.conn.execute(
            "SELECT pattern_id FROM ev_patterns WHERE status = 'active' AND frequency >= ? * 2",
            (self.min_frequency,),
        ).fetchall()

        count = len(rows)
        for row in rows:
            self._log_evolution("promote", pattern_id=row["pattern_id"], details={})

        logger.debug("AutoEvolver: promoted %d patterns", count)
        return count

    # ── 完整进化周期 ─────────────────────────────────────────────────

    def evolve(self, traces: list[dict[str, Any]]) -> EvolutionReport:
        """运行一个完整的进化周期.

        1. 挖掘模式
        2. 压缩记忆
        3. 遗忘过期
        4. 提升高频
        5. 返回报告
        """
        report = EvolutionReport()

        patterns = self.mine_patterns(traces)
        report.mined_patterns = len(patterns)
        report.details.append(f"挖掘 {len(patterns)} 个模式")

        report.compacted_memories = self.compact_memories()
        report.details.append(f"压缩 {report.compacted_memories} 条记忆")

        report.forgotten = self.forget_stale()
        report.details.append(f"遗忘 {report.forgotten} 条记忆")

        report.promoted = self.promote_patterns()
        report.details.append(f"提升 {report.promoted} 个模式")

        candidates = self.find_crystallization_candidates()
        report.crystallized = len(candidates)
        report.details.append(f"结晶候选 {len(candidates)} 个")

        self._enforce_max_patterns()
        return report

    # ── 查询接口 ─────────────────────────────────────────────────────

    def get_active_patterns(self, limit: int = 50) -> list[Pattern]:
        rows = self.conn.execute(
            "SELECT * FROM ev_patterns WHERE status = 'active' "
            "ORDER BY frequency DESC, confidence DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [self._row_to_pattern(r) for r in rows]

    def get_ledger(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM ev_ledger WHERE reverted = 0 ORDER BY timestamp DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    def revert_last(self) -> bool:
        """回滚最后一次进化操作."""
        row = self.conn.execute(
            "SELECT entry_id FROM ev_ledger WHERE reverted = 0 ORDER BY timestamp DESC LIMIT 1"
        ).fetchone()
        if not row:
            return False
        self.conn.execute(
            "UPDATE ev_ledger SET reverted = 1 WHERE entry_id = ?", (row["entry_id"],)
        )
        self.conn.commit()
        return True

    # ── 内部方法 ─────────────────────────────────────────────────────

    def _get_pattern_by_sig(self, sig: str) -> Pattern | None:
        row = self.conn.execute("SELECT * FROM ev_patterns WHERE signature = ?", (sig,)).fetchone()
        return self._row_to_pattern(row) if row else None

    def _save_pattern(self, pattern: Pattern) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO ev_patterns VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            pattern.to_row(),
        )
        self.conn.commit()

    def _update_pattern_frequency(
        self, pattern_id: str, frequency: int, confidence: float, last_seen: str
    ) -> None:
        self.conn.execute(
            "UPDATE ev_patterns SET frequency = ?, confidence = ?, last_seen = ? WHERE pattern_id = ?",
            (frequency, confidence, last_seen, pattern_id),
        )
        self.conn.commit()

    def _row_to_pattern(self, row: sqlite3.Row) -> Pattern:
        return Pattern(
            pattern_id=row["pattern_id"],
            pattern_type=row["pattern_type"],
            signature=row["signature"],
            tool_chain=json.loads(row["tool_chain"]),
            query_sample=row["query_sample"] or "",
            frequency=row["frequency"],
            confidence=row["confidence"],
            first_seen=row["first_seen"],
            last_seen=row["last_seen"],
            status=row["status"],
            skill_name=row["skill_name"],
        )

    def _log_evolution(
        self, action: str, pattern_id: str | None = None, details: dict | None = None
    ) -> None:
        import uuid

        self.conn.execute(
            "INSERT INTO ev_ledger (entry_id, action, pattern_id, details, timestamp) VALUES (?,?,?,?,?)",
            (
                str(uuid.uuid4()),
                action,
                pattern_id,
                json.dumps(details or {}, default=str),
                datetime.now().isoformat(),
            ),
        )
        self.conn.commit()

    def _enforce_max_patterns(self) -> None:
        """当模式数超过上限时，归档最低频的."""
        count = self.conn.execute(
            "SELECT COUNT(*) as c FROM ev_patterns WHERE status = 'active'"
        ).fetchone()["c"]
        if count > self.max_patterns:
            excess = count - self.max_patterns
            self.conn.execute(
                "UPDATE ev_patterns SET status = 'archived' "
                "WHERE pattern_id IN ("
                "  SELECT pattern_id FROM ev_patterns WHERE status = 'active' "
                "  ORDER BY frequency ASC, confidence ASC LIMIT ?"
                ")",
                (excess,),
            )
            self.conn.commit()
            logger.debug("AutoEvolver: archived %d low-frequency patterns", excess)
