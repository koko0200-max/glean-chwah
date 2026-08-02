"""HybridMemory — 混合检索 + 遗忘曲线 + 去重的记忆层增强。

解决 ``UnifiedMemory`` 的四个结构性缺口：

1. **检索割裂** —— 原实现只有 FTS5 关键词检索，``gleanchwah.rag.vector_store``
   与 ``rag.embedder`` 完全没有接入 core 记忆层。同义、改写、跨语言的查询
   会直接漏召回（"发货量下滑" 检索不到 "出货下降"）。
   本模块用 **RRF（Reciprocal Rank Fusion）** 融合关键词与向量两路召回。

2. **缺少 update()** —— 原 ``memory.py`` 的 ``TRIGGER_FTS_UPDATE`` 注释声称
   "UPDATE must be handled in Python (update method)"，但类里根本没有该方法。
   记忆一旦写入无法修正，只能删了重建（且会丢 created_at）。

3. **无遗忘机制** —— 没有重要度、访问计数、时间衰减，记忆库只增不减，
   检索信噪比随使用时间单调恶化。本模块引入 Ebbinghaus 式衰减：
   ``effective = importance * exp(-Δt / half_life) + log1p(access_count) * boost``

4. **无去重** —— 同一事实反复写入会挤占 top_k 名额。本模块提供
   基于向量余弦相似度的近重复合并。

设计原则：**继承而非改写**。``HybridMemory`` 继承 ``UnifiedMemory``，
原有调用点零改动即可平滑升级；向量后端不可用时自动退化为纯 FTS5，
不引入硬依赖。

用法::

    from gleanchwah.core.memory_hybrid import HybridMemory

    mem = HybridMemory()                      # 直接替换 UnifiedMemory()
    mem.ingest("新昌基地7月PE发货1.2万吨", source="daily:2026-07-30",
               importance=0.9)
    hits = mem.search("出货情况", top_k=5)      # 关键词+向量融合召回
    mem.update(hits[0].id, "新昌基地7月PE发货1.25万吨")
    mem.decay_sweep(dry_run=False)            # 清理低价值记忆
"""

from __future__ import annotations

import json
import logging
import math
import sqlite3
import struct
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

try:
    from gleanchwah.core.memory import (
        ALL_LAYERS,
        LAYER_L1,
        MemoryEntry,
        UnifiedMemory,
        _fts_tokenize,
        _sanitize_fts5_query,
    )
except ModuleNotFoundError:  # 包初始化含重依赖(dotenv等)时，按路径直载兄弟模块
    import importlib.util as _ilu
    import sys as _sys

    _mem_path = Path(__file__).with_name("memory.py")
    _spec = _ilu.spec_from_file_location("_gleanchwah_core_memory", _mem_path)
    _mod = _ilu.module_from_spec(_spec)
    _sys.modules["_gleanchwah_core_memory"] = _mod
    _spec.loader.exec_module(_mod)
    ALL_LAYERS = _mod.ALL_LAYERS
    LAYER_L1 = _mod.LAYER_L1
    MemoryEntry = _mod.MemoryEntry
    UnifiedMemory = _mod.UnifiedMemory
    _fts_tokenize = _mod._fts_tokenize
    _sanitize_fts5_query = _mod._sanitize_fts5_query

logger = logging.getLogger(__name__)


# ── 扩展 schema ─────────────────────────────────────────────────────────────

EXTENSION_SQL = """
CREATE TABLE IF NOT EXISTS memory_meta (
    memory_id     INTEGER PRIMARY KEY,
    importance    REAL    NOT NULL DEFAULT 0.5,
    access_count  INTEGER NOT NULL DEFAULT 0,
    last_access   TEXT,
    embedding     BLOB,
    dim           INTEGER NOT NULL DEFAULT 0,
    pinned        INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_meta_importance ON memory_meta(importance);
CREATE INDEX IF NOT EXISTS idx_meta_pinned     ON memory_meta(pinned);
"""

# RRF 常数：论文推荐 60，抑制头部排名的过度主导
RRF_K = 60

# 各层半衰期（天）。层级越高越持久：L0 便签易忘，L3 用户画像近乎永久。
HALF_LIFE_DAYS: dict[str, float] = {
    "L0": 3.0,
    "L1": 14.0,
    "L2": 120.0,
    "L3": 3650.0,
}

# 访问频次对有效分的加成系数
ACCESS_BOOST = 0.08

# 近重复判定阈值（余弦相似度）
DEDUP_THRESHOLD = 0.93


@dataclass
class HybridHit:
    """混合检索命中项：在 MemoryEntry 之上附加融合排序的诊断信息。"""

    entry: MemoryEntry
    rrf_score: float
    fts_rank: int | None
    vec_rank: int | None
    effective_importance: float

    @property
    def id(self) -> int:
        return self.entry.id

    @property
    def content(self) -> str:
        return self.entry.content


# ── 向量序列化（避免引入 numpy 硬依赖）────────────────────────────────────


def _pack(vec: list[float]) -> bytes:
    return struct.pack(f"<{len(vec)}f", *vec)


def _unpack(blob: bytes, dim: int) -> list[float]:
    if not blob or dim <= 0:
        return []
    return list(struct.unpack(f"<{dim}f", blob))


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _now() -> datetime:
    return datetime.now(UTC)


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value[:19], fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


# ── HybridMemory ────────────────────────────────────────────────────────────


class HybridMemory(UnifiedMemory):
    """带混合检索、遗忘曲线与去重能力的记忆层。

    与 ``UnifiedMemory`` 完全接口兼容：``ingest`` / ``search`` / ``forget``
    / ``count`` 签名保持向后兼容，仅新增可选参数与新方法。
    """

    def __init__(
        self,
        memory_dir: str | Path = "~/.gleanchwah/memories/",
        embedder: Any | None = None,
        enable_vector: bool = True,
    ) -> None:
        super().__init__(memory_dir)
        self._embedder = embedder
        self._vector_enabled = enable_vector
        self._init_extension()
        if enable_vector and embedder is None:
            self._embedder = self._make_default_embedder()

    # ── 初始化 ────────────────────────────────────────────────────────────

    def _init_extension(self) -> None:
        with self._lock:
            self.conn.executescript(EXTENSION_SQL)
            self.conn.commit()

    def _make_default_embedder(self) -> Any | None:
        """惰性构造 Embedder；不可用时静默降级为纯 FTS5。"""
        try:
            from gleanchwah.rag.embedder import Embedder

            return Embedder()
        except Exception as exc:  # pragma: no cover - 环境相关
            logger.info("向量后端不可用，退化为纯 FTS5 检索：%s", exc)
            self._vector_enabled = False
            return None

    def _embed(self, text: str) -> list[float]:
        if not self._vector_enabled or self._embedder is None:
            return []
        try:
            return list(self._embedder.embed(text))
        except Exception as _exc:
            logger.debug("embed 失败，跳过向量写入", exc_info=True)
            return []

    # ── 写入 ──────────────────────────────────────────────────────────────

    def ingest(  # type: ignore[override]
        self,
        content: str,
        source: str,
        layer: str = LAYER_L1,
        importance: float = 0.5,
        pinned: bool = False,
        dedup: bool = True,
    ) -> int:
        """写入记忆，并同步建立向量索引与元数据。

        Args:
            importance: 主观重要度 0~1，参与衰减后的有效分计算。
            pinned: 置顶记忆永不被 ``decay_sweep`` 清理。
            dedup: 写入前做近重复检查，命中则合并（提升原条目重要度）而非新增。

        Returns:
            新条目 id；若命中去重则返回被合并的既有条目 id。
        """
        vec = self._embed(content)

        if dedup and vec:
            dup_id = self._find_duplicate(vec, layer)
            if dup_id is not None:
                self._bump_importance(dup_id, delta=0.05)
                logger.debug("记忆去重命中 #%d，合并而非新增", dup_id)
                return dup_id

        row_id = super().ingest(content, source, layer)

        with self._lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO memory_meta "
                "(memory_id, importance, access_count, last_access, embedding, dim, pinned) "
                "VALUES (?, ?, 0, ?, ?, ?, ?)",
                (
                    row_id,
                    max(0.0, min(1.0, importance)),
                    _now().strftime("%Y-%m-%d %H:%M:%S"),
                    _pack(vec) if vec else None,
                    len(vec),
                    1 if pinned else 0,
                ),
            )
            self.conn.commit()
        return row_id

    def update(self, memory_id: int, content: str) -> bool:
        """修正既有记忆内容，同步刷新 FTS 索引与向量。

        这是原 ``UnifiedMemory`` 注释里承诺却未实现的方法。FTS5 外部表无法
        靠触发器更新，必须在 Python 侧显式维护三处：主表、FTS 表、向量元表。
        """
        with self._lock:
            cur = self.conn.execute(
                "UPDATE memory_entries SET content = ?, updated_at = datetime('now') WHERE id = ?",
                (content, memory_id),
            )
            if cur.rowcount == 0:
                return False

            self.conn.execute(
                "UPDATE memory_fts SET content = ? WHERE rowid = ?",
                (_fts_tokenize(content), memory_id),
            )
            vec = self._embed(content)
            self.conn.execute(
                "UPDATE memory_meta SET embedding = ?, dim = ? WHERE memory_id = ?",
                (_pack(vec) if vec else None, len(vec), memory_id),
            )
            self.conn.commit()
        logger.debug("更新记忆 #%d", memory_id)
        return True

    def forget(self, memory_id: int) -> bool:  # type: ignore[override]
        ok = super().forget(memory_id)
        if ok:
            with self._lock:
                self.conn.execute("DELETE FROM memory_meta WHERE memory_id = ?", (memory_id,))
                self.conn.commit()
        return ok

    # ── 检索 ──────────────────────────────────────────────────────────────

    def search(  # type: ignore[override]
        self,
        query: str,
        top_k: int = 5,
        layers: list[str] | None = None,
    ) -> list[MemoryEntry]:
        """接口兼容的检索入口，内部走混合召回。"""
        return [h.entry for h in self.hybrid_search(query, top_k=top_k, layers=layers)]

    def hybrid_search(
        self,
        query: str,
        top_k: int = 5,
        layers: list[str] | None = None,
        candidate_k: int = 30,
        importance_weight: float = 0.25,
    ) -> list[HybridHit]:
        """RRF 融合的混合检索。

        为什么用 RRF 而不是分数加权？因为 FTS5 的 ``rank``（BM25 变体，负值）
        与余弦相似度（0~1）**量纲不可比**，直接加权需要脆弱的归一化。RRF 只
        用排名不用分数，天然免疫量纲问题：``score = Σ 1/(k + rank_i)``。

        Args:
            candidate_k: 每路召回的候选数，需 >> top_k 才能让融合生效。
            importance_weight: 衰减后重要度在最终排序中的权重（0 则纯相关性）。
        """
        layers = layers or list(ALL_LAYERS)

        fts_ids = self._fts_candidates(query, candidate_k, layers)
        vec_ids = self._vector_candidates(query, candidate_k, layers)

        if not fts_ids and not vec_ids:
            return []

        fts_rank = {mid: i for i, mid in enumerate(fts_ids)}
        vec_rank = {mid: i for i, mid in enumerate(vec_ids)}

        rrf: dict[int, float] = {}
        for mid, r in fts_rank.items():
            rrf[mid] = rrf.get(mid, 0.0) + 1.0 / (RRF_K + r + 1)
        for mid, r in vec_rank.items():
            rrf[mid] = rrf.get(mid, 0.0) + 1.0 / (RRF_K + r + 1)

        hits: list[HybridHit] = []
        for mid, base in rrf.items():
            entry = self._load_entry(mid)
            if entry is None:
                continue
            eff = self.effective_importance(mid)
            final = base * (1.0 - importance_weight) + eff * importance_weight * (1.0 / RRF_K)
            hits.append(
                HybridHit(
                    entry=entry,
                    rrf_score=final,
                    fts_rank=fts_rank.get(mid),
                    vec_rank=vec_rank.get(mid),
                    effective_importance=eff,
                ),
            )

        hits.sort(key=lambda h: h.rrf_score, reverse=True)
        top = hits[:top_k]
        self._touch([h.entry.id for h in top])
        return top

    def _fts_candidates(self, query: str, k: int, layers: list[str]) -> list[int]:
        fts_query = _sanitize_fts5_query(query)
        if not fts_query:
            return []
        placeholders = ",".join("?" for _ in layers)
        sql = (
            "SELECT e.id FROM memory_entries e "
            "JOIN memory_fts fts ON e.id = fts.rowid "
            f"WHERE memory_fts MATCH ? AND e.layer IN ({placeholders}) "  # nosec B608
            "ORDER BY fts.rank LIMIT ?"
        )
        with self._lock:
            try:
                rows = self.conn.execute(sql, [fts_query, *layers, k]).fetchall()
            except sqlite3.OperationalError:
                logger.debug("FTS 查询失败", exc_info=True)
                return []
        return [r["id"] for r in rows]

    def _vector_candidates(self, query: str, k: int, layers: list[str]) -> list[int]:
        qvec = self._embed(query)
        if not qvec:
            return []
        placeholders = ",".join("?" for _ in layers)
        sql = (
            "SELECT m.memory_id AS id, m.embedding, m.dim FROM memory_meta m "
            "JOIN memory_entries e ON e.id = m.memory_id "
            f"WHERE m.dim > 0 AND e.layer IN ({placeholders})"  # nosec B608
        )
        with self._lock:
            rows = self.conn.execute(sql, layers).fetchall()

        scored: list[tuple[float, int]] = []
        for r in rows:
            v = _unpack(r["embedding"], r["dim"])
            if len(v) != len(qvec):
                continue
            scored.append((_cosine(qvec, v), r["id"]))
        scored.sort(reverse=True)
        return [mid for _, mid in scored[:k]]

    def _load_entry(self, memory_id: int) -> MemoryEntry | None:
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM memory_entries WHERE id = ?",
                (memory_id,),
            ).fetchone()
        if row is None:
            return None
        try:
            meta = json.loads(row["metadata"] or "{}")
        except Exception as _exc:
            meta = {}
        return MemoryEntry(
            id=row["id"],
            layer=row["layer"],
            source=row["source"],
            content=row["content"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            metadata=meta,
        )

    # ── 遗忘曲线 ──────────────────────────────────────────────────────────

    def effective_importance(self, memory_id: int) -> float:
        """按 Ebbinghaus 衰减 + 访问加成计算有效重要度。

        ``eff = importance * exp(-ln2 * Δdays / half_life) + log1p(access) * boost``

        置顶记忆恒返回 1.0。这个公式的核心直觉：**记忆价值随时间指数衰减，
        但每次被检索命中都会"复习"一次，把它往回拉。** 与人的记忆一致。
        """
        with self._lock:
            row = self.conn.execute(
                "SELECT m.importance, m.access_count, m.pinned, e.layer, e.created_at, m.last_access "
                "FROM memory_meta m JOIN memory_entries e ON e.id = m.memory_id "
                "WHERE m.memory_id = ?",
                (memory_id,),
            ).fetchone()
        if row is None:
            return 0.0
        if row["pinned"]:
            return 1.0

        ref = _parse_ts(row["last_access"]) or _parse_ts(row["created_at"]) or _now()
        delta_days = max(0.0, (_now() - ref).total_seconds() / 86400.0)
        half_life = HALF_LIFE_DAYS.get(row["layer"], 14.0)

        decayed = row["importance"] * math.exp(-math.log(2) * delta_days / half_life)
        boost = math.log1p(row["access_count"]) * ACCESS_BOOST
        return max(0.0, min(1.0, decayed + boost))

    def _touch(self, ids: list[int]) -> None:
        """记录一次检索命中（相当于"复习"）。"""
        if not ids:
            return
        now = _now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock:
            self.conn.executemany(
                "UPDATE memory_meta SET access_count = access_count + 1, last_access = ? "
                "WHERE memory_id = ?",
                [(now, i) for i in ids],
            )
            self.conn.commit()

    def _bump_importance(self, memory_id: int, delta: float) -> None:
        with self._lock:
            self.conn.execute(
                "UPDATE memory_meta SET importance = MIN(1.0, importance + ?) WHERE memory_id = ?",
                (delta, memory_id),
            )
            self.conn.commit()

    def decay_sweep(
        self,
        threshold: float = 0.05,
        protect_layers: tuple[str, ...] = ("L2", "L3"),
        dry_run: bool = True,
    ) -> list[int]:
        """清理有效重要度低于阈值的记忆。

        默认 ``dry_run=True``——**删除记忆是不可逆操作，必须先看清单再执行**。
        L2/L3 层（长期结论、用户画像）默认受保护，只清理 L0/L1 的临时噪声。

        Returns:
            被清理（或将被清理）的 memory_id 列表。
        """
        with self._lock:
            rows = self.conn.execute(
                "SELECT m.memory_id AS id, e.layer FROM memory_meta m "
                "JOIN memory_entries e ON e.id = m.memory_id WHERE m.pinned = 0",
            ).fetchall()

        doomed = [
            r["id"]
            for r in rows
            if r["layer"] not in protect_layers and self.effective_importance(r["id"]) < threshold
        ]
        if not dry_run:
            for mid in doomed:
                self.forget(mid)
            logger.info("decay_sweep 清理 %d 条低价值记忆", len(doomed))
        return doomed

    # ── 情节→语义压缩（consolidation） ──────────────────────────────────

    @staticmethod
    def _content_sim(a: str, b: str) -> float:
        """内容相似度：字符 2-gram 的 Jaccard。

        为什么不用词/FTS 分词？中文在 unicode61 下整串成词，近义改写
        检测不到；字符 2-gram 对中文与英文都稳健，能抓住「长公共前缀」
        类的近似重复（如「新昌…1.2万吨」与「新昌…1.25万吨」）。
        """

        def _grams(s: str) -> set[str]:
            s = s or ""
            return {s[i : i + 2] for i in range(len(s) - 1)} if len(s) > 1 else {s}

        ga, gb = _grams(a), _grams(b)
        if not ga or not gb:
            return 0.0
        union = ga | gb
        return len(ga & gb) / len(union)

    def consolidate(
        self,
        similarity: float = 0.8,
        min_cluster: int = 2,
        layers: tuple[str, ...] = ("L1",),
        target_layer: str = "L2",
        dry_run: bool = True,
    ) -> list[dict[str, Any]]:
        """情节→语义压缩：把高度相似的低层碎片合并为单条语义记忆。

        与 ``decay_sweep``（只删低价值）不同，本方法做的是**聚合**——
        把语义重叠的若干 L1 片段压成一条 L2 语义记忆，既省存储又提升
        检索信噪比。默认 ``dry_run=True`` 先看清单。

        Args:
            similarity:   合并阈值（字符 2gram Jaccard）。
            min_cluster:  达到该数量的相似组才合并。
            layers:       参与合并的源层（默认只压 L1 情节记忆）。
            target_layer: 合并后落到的层（默认 L2 语义层）。
            dry_run:      True 只返回计划不落库。

        Returns:
            每条合并计划：{cluster_size, kept_id, removed_ids, content}。
        """
        placeholders = ",".join("?" for _ in layers)
        with self._lock:
            rows = self.conn.execute(  # nosec B608
                f"SELECT id, content FROM memory_entries WHERE layer IN ({placeholders})",
                list(layers),
            ).fetchall()
        entries = [(int(r["id"]), r["content"]) for r in rows]

        clusters: list[list[tuple[int, str]]] = []
        used: set[int] = set()
        for i, (id_i, c_i) in enumerate(entries):
            if id_i in used:
                continue
            cluster = [(id_i, c_i)]
            used.add(id_i)
            for j, (id_j, c_j) in enumerate(entries):
                if j <= i or id_j in used:
                    continue
                if self._content_sim(c_i, c_j) >= similarity:
                    cluster.append((id_j, c_j))
                    used.add(id_j)
            if len(cluster) >= min_cluster:
                clusters.append(cluster)

        plans: list[dict[str, Any]] = []
        for cluster in clusters:
            ids = [c[0] for c in cluster]
            # 保序去重合并内容
            merged = "\n".join(dict.fromkeys(c[1] for c in cluster))
            kept: int | None = None
            removed = list(ids)
            if not dry_run:
                kept = self.ingest(
                    merged,
                    source="consolidated",
                    layer=target_layer,
                    importance=0.7,
                    dedup=False,
                )
                for old in ids:
                    if old != kept:
                        self.forget(old)
                removed = [old for old in ids if old != kept]
                logger.info("consolidate 合并 %d 条 L1 → #%d", len(ids), kept)
            plans.append(
                {
                    "cluster_size": len(ids),
                    "kept_id": kept,
                    "removed_ids": removed,
                    "content": merged,
                }
            )
        return plans

    # ── 去重 ──────────────────────────────────────────────────────────────

    def _find_duplicate(self, vec: list[float], layer: str) -> int | None:
        with self._lock:
            rows = self.conn.execute(
                "SELECT m.memory_id AS id, m.embedding, m.dim FROM memory_meta m "
                "JOIN memory_entries e ON e.id = m.memory_id "
                "WHERE m.dim = ? AND e.layer = ?",
                (len(vec), layer),
            ).fetchall()
        for r in rows:
            if _cosine(vec, _unpack(r["embedding"], r["dim"])) >= DEDUP_THRESHOLD:
                return int(r["id"])
        return None

    def stats(self) -> dict[str, Any]:
        """记忆库健康度快照，便于在 Dashboard 上暴露。"""
        with self._lock:
            total = self.conn.execute("SELECT COUNT(*) c FROM memory_entries").fetchone()["c"]
            vec_n = self.conn.execute(
                "SELECT COUNT(*) c FROM memory_meta WHERE dim > 0",
            ).fetchone()["c"]
            by_layer = {
                r["layer"]: r["c"]
                for r in self.conn.execute(
                    "SELECT layer, COUNT(*) c FROM memory_entries GROUP BY layer",
                ).fetchall()
            }
        return {
            "total": total,
            "vectorized": vec_n,
            "vector_coverage": round(vec_n / total, 3) if total else 0.0,
            "by_layer": by_layer,
            "vector_enabled": self._vector_enabled,
            "decay_candidates": len(self.decay_sweep(dry_run=True)),
        }


__all__ = ["HybridHit", "HybridMemory"]
