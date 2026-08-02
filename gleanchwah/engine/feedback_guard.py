"""FeedbackCircuitBreaker — 反馈回灌的「负例熔断 / 信任衰减」守门人。

为什么需要它
------------
``SelfHealingSQL`` 现在会把每次执行结果回灌语义层（成功记正例、失败记负例）。
但闭环一旦常驻运行，有两个隐患：

1. **盲目自转**：若上游 schema 漂移、旧成功 SQL 开始批量失败，反馈仍不停写入，
   语义层会被「过时的成功 + 新鲜的失败」持续拉扯、逐渐失真。
2. **污染扩散**：坏 SQL 在熔断前可能已写进 ``query_log``，被后续 few-shot 复用。

本断路器监控**滑动窗口内的失败率**，越界即 ``OPEN`` → 暂停回灌并告警；
进入 ``OPEN`` 后累计若干观察自动转 ``HALF_OPEN`` 试探，连续成功则复原。
配合 ``SemanticContextLayer.decay_trust`` 的信任衰减，形成「写前防污染 + 存量防僵化」双保险。

状态机
------
  CLOSED    正常：每次执行结果都回灌语义层。
  OPEN      熔断：暂停回灌（避免坏 SQL 持续污染语义层），触发 on_open 告警；
            累计 half_open_after 次观察后自动转 HALF_OPEN 试探。
  HALF_OPEN 试探：允许有限回灌；连续 half_open_success 次成功 → CLOSED，
            任一次失败 → 回 OPEN。
"""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Callable

logger = logging.getLogger(__name__)


class FeedbackCircuitBreaker:
    """滑动窗口失败率熔断：保护语义层不被坏反馈污染。"""

    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"

    def __init__(
        self,
        window: int = 20,
        failure_threshold: float = 0.5,
        min_samples: int = 5,
        half_open_after: int = 5,
        half_open_success: int = 3,
        on_open: Callable[[], None] | None = None,
    ) -> None:
        self.window = max(1, int(window))
        self.failure_threshold = float(failure_threshold)
        self.min_samples = max(1, int(min_samples))
        self.half_open_after = max(1, int(half_open_after))
        self.half_open_success = max(1, int(half_open_success))
        self.on_open = on_open

        self._outcomes: deque[bool] = deque(maxlen=self.window)
        self._state = self.CLOSED
        self._open_count = 0  # OPEN 期间累计的观察次数（用于转 HALF_OPEN）
        self._half_success = 0  # HALF_OPEN 期间连续成功计数
        self.trips = 0  # 累计熔断次数（供监控）

    # -- 查询接口 ---------------------------------------------------------------

    @property
    def state(self) -> str:
        return self._state

    def allow_feedback(self) -> bool:
        """是否允许回灌。OPEN 时暂停，其余状态放行。"""
        return self._state != self.OPEN

    def failure_rate(self) -> float:
        if not self._outcomes:
            return 0.0
        return sum(1 for o in self._outcomes if not o) / len(self._outcomes)

    # -- 状态转移 ---------------------------------------------------------------

    def observe(self, success: bool) -> None:
        """喂入一次执行结果，推进状态机。无论当前状态都会记录（保证可恢复）。"""
        self._outcomes.append(bool(success))

        if self._state == self.OPEN:
            self._open_count += 1
            if self._open_count >= self.half_open_after:
                self._state = self.HALF_OPEN
                self._open_count = 0
                self._half_success = 0
            return

        if self._state == self.HALF_OPEN:
            if success:
                self._half_success += 1
                if self._half_success >= self.half_open_success:
                    self._state = self.CLOSED
            else:
                self._state = self.OPEN
                self._open_count = 0
            return

        # CLOSED：样本足够且失败率越界 → 熔断
        if len(self._outcomes) >= self.min_samples and self.failure_rate() > self.failure_threshold:
            self._state = self.OPEN
            self._open_count = 0
            self.trips += 1
            self._fire_open()

    def _fire_open(self) -> None:
        logger.warning(
            "反馈熔断触发 OPEN：暂停语义层回灌（失败率=%.2f, 窗口样本=%d）。建议核查上游 schema 是否漂移。",
            self.failure_rate(),
            len(self._outcomes),
        )
        if self.on_open is not None:
            try:
                self.on_open()
            except Exception as _exc:  # pragma: no cover - 告警回调不应影响主干
                logger.debug("on_open 回调异常", exc_info=True)

    def alert(self, question: str, sql: str, success: bool) -> None:
        """OPEN 期间被跳过回灌时调用，记录一次「本应写入但被熔断拦截」的事件。"""
        logger.info("反馈被熔断拦截（未写入语义层）：success=%s, 问题=%s", success, question)

    def reset(self) -> None:
        """复位为 CLOSED（测试或人工确认 schema 已修复后调用）。"""
        self._outcomes.clear()
        self._state = self.CLOSED
        self._open_count = 0
        self._half_success = 0
