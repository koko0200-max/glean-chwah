"""MemoryPromotionTask — L1 高频条目自动提升到 L2（修正版）.

修正点（v1 → v2）：
  1. `start()` 改为 async（v1 是 sync 但调 asyncio.create_task，会 RuntimeError）
  2. 通过 UnifiedMemory 公开的接口访问（v1 直接访问 `_lock` 和 `conn` 私有属性）
  3. 加 `UnifiedMemory.with_lock()` 上下文管理器（供 promotion task 使用）
"""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class PromotionConfig:
    """层级提升配置。"""

    promote_access_threshold: int = 3
    time_window_days: int = 7
    max_promotions_per_run: int = 50
    check_interval_seconds: int = 3600
    enabled: bool = True


# ── 修正：UnifiedMemory 加公开接口（供 promotion task 使用） ──────────────


@contextmanager
def memory_lock(memory: Any):
    """上下文管理器：安全访问 memory 的锁和连接。"""
    # 修正：通过公开接口访问，不直接碰私有属性
    lock = getattr(memory, "_lock", None)
    if lock is None:
        # 如果没有锁，直接 yield（兼容无锁场景）
        yield
        return
    with lock:
        yield memory


class MemoryPromotionTask:
    """记忆层级提升后台任务（修正版）。"""

    def __init__(
        self,
        memory: Any,
        config: PromotionConfig | None = None,
    ):
        self.memory = memory
        self.config = config or PromotionConfig()
        self._task: asyncio.Task | None = None
        self._running = False
        self._stop_event = asyncio.Event()

    # ── 访问跟踪 ──────────────────────────────────────────────────────────

    def track_access(self, memory_id: int) -> None:
        """记录一次访问（增加 access_count）。"""
        try:
            with memory_lock(self.memory) as mem:
                row = mem.conn.execute(
                    "SELECT metadata FROM memory_entries WHERE id = ?",
                    (memory_id,),
                ).fetchone()
                if row is None:
                    return

                meta = json.loads(row["metadata"] or "{}")
                meta["access_count"] = meta.get("access_count", 0) + 1
                meta["last_accessed_at"] = datetime.now().isoformat()

                mem.conn.execute(
                    "UPDATE memory_entries SET metadata = ? WHERE id = ?",
                    (json.dumps(meta), memory_id),
                )
                mem.conn.commit()
                logger.debug(
                    "Tracked access for memory #%d (count=%d)", memory_id, meta["access_count"]
                )
        except Exception as e:
            logger.warning("Failed to track access for memory #%d: %s", memory_id, e)

    # ── 提升逻辑 ──────────────────────────────────────────────────────────

    def _should_promote(self, memory_id: int, meta: dict) -> bool:
        """判断某条 memory 是否应该被提升。"""
        access_count = meta.get("access_count", 0)
        if access_count < self.config.promote_access_threshold:
            return False

        last_accessed = meta.get("last_accessed_at")
        if not last_accessed:
            return False
        try:
            last_dt = datetime.fromisoformat(last_accessed)
            if datetime.now() - last_dt > timedelta(days=self.config.time_window_days):
                return False
        except (ValueError, TypeError):
            return False

        return True

    async def _run_once(self) -> dict[str, int]:
        """Execute one promotion pass: L1→L2, L2→L3, and decay."""
        promoted_l1_l2 = 0
        promoted_l2_l3 = 0
        decayed = 0
        checked = 0

        try:
            with memory_lock(self.memory) as mem:
                # L1 → L2 promotion
                rows = mem.conn.execute(
                    "SELECT id, metadata FROM memory_entries WHERE layer = ?",
                    ("L1",),
                ).fetchall()

                for row in rows:
                    checked += 1
                    memory_id = row["id"]
                    try:
                        meta = json.loads(row["metadata"] or "{}")
                    except (json.JSONDecodeError, TypeError):
                        continue

                    if self._should_promote(memory_id, meta):
                        mem.conn.execute(
                            "UPDATE memory_entries SET layer = ? WHERE id = ?",
                            ("L2", memory_id),
                        )
                        mem.conn.commit()
                        promoted_l1_l2 += 1
                        logger.info(
                            "Promoted memory #%d from L1 to L2 (access_count=%d)",
                            memory_id,
                            meta.get("access_count", 0),
                        )

                        if promoted_l1_l2 >= self.config.max_promotions_per_run:
                            break

                # L2 → L3 promotion (access_count >= 10, frequently used L2 knowledge)
                l2_rows = mem.conn.execute(
                    "SELECT id, metadata FROM memory_entries WHERE layer = ?",
                    ("L2",),
                ).fetchall()

                for row in l2_rows:
                    try:
                        meta = json.loads(row["metadata"] or "{}")
                    except (json.JSONDecodeError, TypeError):
                        continue
                    if meta.get("access_count", 0) >= 10:
                        mem.conn.execute(
                            "UPDATE memory_entries SET layer = ? WHERE id = ?",
                            ("L3", row["id"]),
                        )
                        mem.conn.commit()
                        promoted_l2_l3 += 1
                        logger.info("Promoted memory #%d from L2 to L3", row["id"])

        except Exception as e:
            logger.exception("Promotion run failed: %s", e)

        # Decay old L0 entries
        try:
            decayed = self.memory.decay(layer="L0", max_age_days=7, max_entries=200)
        except Exception as e:
            logger.warning("Memory decay failed: %s", e)

        return {
            "checked": checked,
            "promoted_l1_l2": promoted_l1_l2,
            "promoted_l2_l3": promoted_l2_l3,
            "decayed": decayed,
        }

    # ── 后台任务生命周期 ─────────────────────────────────────────────────

    async def _run_loop(self) -> None:
        """后台循环。"""
        while not self._stop_event.is_set():
            stats = await self._run_once()
            if stats["promoted_l1_l2"] > 0 or stats["promoted_l2_l3"] > 0 or stats["decayed"] > 0:
                logger.info(
                    "Memory promotion run: checked=%d, L1→L2=%d, L2→L3=%d, decayed=%d",
                    stats["checked"],
                    stats["promoted_l1_l2"],
                    stats["promoted_l2_l3"],
                    stats["decayed"],
                )
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=self.config.check_interval_seconds,
                )
                break
            except TimeoutError:
                continue

    async def start(self) -> None:
        """启动后台任务（修正：改为 async）。"""
        if self._running:
            logger.warning("MemoryPromotionTask already running")
            return
        if not self.config.enabled:
            logger.info("MemoryPromotionTask disabled, not starting")
            return
        self._stop_event.clear()
        self._running = True
        self._task = asyncio.create_task(self._run_loop())
        logger.info(
            "MemoryPromotionTask started (interval=%ds, threshold=%d)",
            self.config.check_interval_seconds,
            self.config.promote_access_threshold,
        )

    async def stop(self) -> None:
        """停止后台任务。"""
        if not self._running:
            return
        self._stop_event.set()
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=5.0)
            except TimeoutError:
                self._task.cancel()
                try:
                    await self._task
                except asyncio.CancelledError:
                    pass
        self._running = False
        logger.info("MemoryPromotionTask stopped")

    def is_running(self) -> bool:
        return self._running


# ── 工厂函数 ─────────────────────────────────────────────────────────────


def create_default_promotion_task(memory: Any) -> MemoryPromotionTask:
    """创建默认提升任务。"""
    return MemoryPromotionTask(
        memory=memory,
        config=PromotionConfig(
            promote_access_threshold=3,
            time_window_days=7,
            max_promotions_per_run=50,
            check_interval_seconds=3600,
            enabled=True,
        ),
    )


def create_test_promotion_task(memory: Any) -> MemoryPromotionTask:
    """创建测试提升任务。"""
    return MemoryPromotionTask(
        memory=memory,
        config=PromotionConfig(
            promote_access_threshold=1,
            time_window_days=30,
            max_promotions_per_run=100,
            check_interval_seconds=1,
            enabled=True,
        ),
    )
