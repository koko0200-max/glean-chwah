"""ControlSignals — 协作式中断（stop / pause / resume）。

为什么需要它
------------
四篇 Agentic-UX 文章反复强调同一条「底线」：**开始 / 停止 / 暂停是最基础、也最不能缺
的控制权**。没有它，一个会自我调度、自我复制的自主 Agent 一旦跑偏，就会持续烧算力、
持续产生副作用，而人却按不下刹车。``run_ledger`` 记录了「跑到哪一步」，``risk_policy``
判断了「这一步该不该做」，但都回答不了「**现在立刻停下**」——那正是本模块补的洞。

设计取舍
--------
* **协作式（cooperative），非抢占式（preemptive）** —— 我们不 kill 线程 / 不 raise 进
  正在跑的第三方代码里（那会留下半截副作用、破坏 ``run_ledger`` 的终态收敛）。而是让
  编排器在**每个安全检查点**主动调用 ``checkpoint()``：STOPPED 就抛
  ``StopRequested`` 优雅退出，PAUSED 就在检查点阻塞等待 resume。这与 ``RunLedger`` 的
  「只收敛不重放」哲学一致——停在一个干净的相位边界上。
* **内存 + 文件双通道** —— 内存通道给同进程编排器；**文件通道给外部执行者**（UI、另一
  个进程、运维脚本），只要往控制文件写一行 ``{"state":"stopped"}`` 就能把正在跑的
  Agent 叫停。两者取「更严」的那个（STOPPED > PAUSED > RUNNING）。
* **零侵入** —— 不改 ``session.py`` / ``orchestration.py`` 的既有语义，纯新增；编排器把
  它当可选依赖挂载，不挂载则行为完全不变。

用法::

    ch = ControlChannel(run_id="r1")
    # 编排循环里，每步前：
    for step in steps:
        ch.checkpoint()          # STOPPED -> 抛 StopRequested; PAUSED -> 阻塞至 resume
        do(step)

    # 另一处（UI 线程 / 外部进程）：
    ch.request_stop("用户点击停止")

    # 跨进程：用文件通道
    ch = ControlChannel(run_id="r1", path="run_r1.ctl")
    # 外部：echo '{"state":"stopped"}' > run_r1.ctl
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path
from typing import Any


class ControlState(IntEnum):
    """控制状态。数值即「严重度」——取更严者生效（STOPPED 压过 PAUSED 压过 RUNNING）。"""

    RUNNING = 0
    PAUSED = 1
    STOPPED = 2

    @property
    def label(self) -> str:
        return self.name


class StopRequested(Exception):
    """协作式停止信号：在检查点被抛出，供编排器优雅退出。

    这是**受控异常**，不是错误——编排器应捕获它并把该运行收敛为 CANCELLED 终态，
    而不是当成失败或让它冒泡成崩溃。
    """

    def __init__(self, reason: str = "", run_id: str | None = None) -> None:
        self.reason = reason
        self.run_id = run_id
        super().__init__(reason or "stop requested")


@dataclass
class _Signal:
    state: ControlState = ControlState.RUNNING
    reason: str = ""
    ts: float = 0.0


class ControlChannel:
    """单个运行的协作式中断通道（内存 + 可选文件）。

    线程安全：内存状态由一把锁守护；文件通道每次读取即时反映外部写入。
    """

    def __init__(
        self,
        run_id: str | None = None,
        path: str | Path | None = None,
        poll_interval: float = 0.05,
    ) -> None:
        self.run_id = run_id
        self.path = Path(path) if path is not None else None
        self.poll_interval = max(0.001, float(poll_interval))
        self._lock = threading.RLock()
        self._sig = _Signal(ts=time.time())
        self._resumed = threading.Event()
        self._resumed.set()

    # -- 写入信号 -----------------------------------------------------------

    def request_stop(self, reason: str = "") -> None:
        """请求停止（不可撤销的终止意图）。同进程与文件通道同时置位。"""
        self._set(ControlState.STOPPED, reason)

    def request_pause(self, reason: str = "") -> None:
        """请求暂停：检查点将阻塞，直到 ``resume()`` 或 ``request_stop()``。"""
        with self._lock:
            if self._sig.state == ControlState.STOPPED:
                return  # 已停止，暂停无意义
            self._sig = _Signal(ControlState.PAUSED, reason, time.time())
            self._resumed.clear()
            self._write_file(self._sig)

    def resume(self, reason: str = "") -> None:
        """从暂停恢复。对已 STOPPED 的通道无效（停止不可逆）。"""
        with self._lock:
            if self._sig.state == ControlState.STOPPED:
                return
            self._sig = _Signal(ControlState.RUNNING, reason, time.time())
            self._resumed.set()
            self._write_file(self._sig)

    def _set(self, state: ControlState, reason: str) -> None:
        with self._lock:
            self._sig = _Signal(state, reason, time.time())
            if state != ControlState.PAUSED:
                self._resumed.set()
            else:
                self._resumed.clear()
            self._write_file(self._sig)

    # -- 读取信号（内存 vs 文件取更严者） -----------------------------------

    def state(self) -> ControlState:
        with self._lock:
            mem = self._sig.state
        fil = self._read_file_state()
        return mem if mem >= fil else fil

    @property
    def reason(self) -> str:
        with self._lock:
            return self._sig.reason

    def is_stopped(self) -> bool:
        return self.state() == ControlState.STOPPED

    def is_paused(self) -> bool:
        return self.state() == ControlState.PAUSED

    # -- 检查点（编排器每步调用） -------------------------------------------

    def checkpoint(self, on_pause: Callable[[], Any] | None = None) -> None:
        """同步检查点：STOPPED 抛 ``StopRequested``；PAUSED 阻塞轮询直到恢复/停止。

        ``on_pause`` 可选，进入暂停时回调一次（如打点日志 / 通知 UI）。
        """
        st = self.state()
        if st == ControlState.STOPPED:
            raise StopRequested(self.reason, self.run_id)
        if st == ControlState.PAUSED:
            if on_pause is not None:
                try:
                    on_pause()
                except Exception as _exc:  # 通知回调不得反噬主流程
                    pass
            while True:
                # 文件通道可能被外部改成 STOPPED —— 每轮重判
                cur = self.state()
                if cur == ControlState.STOPPED:
                    raise StopRequested(self.reason, self.run_id)
                if cur != ControlState.PAUSED:
                    return
                time.sleep(self.poll_interval)

    async def acheckpoint(self, on_pause: Callable[[], Any] | None = None) -> None:
        """异步检查点：语义同 ``checkpoint``，但用 ``asyncio.sleep`` 不阻塞事件循环。"""
        st = self.state()
        if st == ControlState.STOPPED:
            raise StopRequested(self.reason, self.run_id)
        if st == ControlState.PAUSED:
            if on_pause is not None:
                try:
                    out = on_pause()
                    if asyncio.iscoroutine(out):
                        await out
                except Exception as _exc:
                    pass
            while True:
                cur = self.state()
                if cur == ControlState.STOPPED:
                    raise StopRequested(self.reason, self.run_id)
                if cur != ControlState.PAUSED:
                    return
                await asyncio.sleep(self.poll_interval)

    # -- 文件通道 -----------------------------------------------------------

    def _write_file(self, sig: _Signal) -> None:
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps({"state": sig.state.label.lower(), "reason": sig.reason, "ts": sig.ts}),
                encoding="utf-8",
            )
        except Exception as _exc:  # 文件通道 best-effort，写失败不影响内存通道
            pass

    def _read_file_state(self) -> ControlState:
        if self.path is None or not self.path.exists():
            return ControlState.RUNNING
        try:
            obj = json.loads(self.path.read_text(encoding="utf-8") or "{}")
            name = str(obj.get("state", "running")).upper()
            return ControlState[name] if name in ControlState.__members__ else ControlState.RUNNING
        except Exception as _exc:
            return ControlState.RUNNING

    def clear_file(self) -> None:
        """清理文件通道（运行结束后调用，避免陈旧信号误伤下次运行）。"""
        if self.path is not None:
            try:
                self.path.unlink(missing_ok=True)
            except Exception as _exc:
                pass


class ControlRegistry:
    """多运行的中断通道注册表：编排器按 ``run_id`` 取通道，UI/外部按 ``run_id`` 发信号。"""

    def __init__(self, base_dir: str | Path | None = None) -> None:
        self._chans: dict[str, ControlChannel] = {}
        self._lock = threading.Lock()
        self.base_dir = Path(base_dir) if base_dir is not None else None

    def channel(self, run_id: str) -> ControlChannel:
        """取（或惰性创建）某运行的通道。有 ``base_dir`` 时自动挂文件通道。"""
        with self._lock:
            ch = self._chans.get(run_id)
            if ch is None:
                path = (self.base_dir / f"{run_id}.ctl") if self.base_dir is not None else None
                ch = ControlChannel(run_id=run_id, path=path)
                self._chans[run_id] = ch
            return ch

    def request_stop(self, run_id: str, reason: str = "") -> bool:
        with self._lock:
            ch = self._chans.get(run_id)
        if ch is None and self.base_dir is not None:
            ch = self.channel(run_id)
        if ch is None:
            return False
        ch.request_stop(reason)
        return True

    def request_pause(self, run_id: str, reason: str = "") -> bool:
        ch = self._chans.get(run_id)
        if ch is None:
            return False
        ch.request_pause(reason)
        return True

    def resume(self, run_id: str, reason: str = "") -> bool:
        ch = self._chans.get(run_id)
        if ch is None:
            return False
        ch.resume(reason)
        return True

    def discard(self, run_id: str) -> None:
        with self._lock:
            ch = self._chans.pop(run_id, None)
        if ch is not None:
            ch.clear_file()

    def active(self) -> list[str]:
        with self._lock:
            return list(self._chans.keys())


__all__ = [
    "ControlState",
    "StopRequested",
    "ControlChannel",
    "ControlRegistry",
]
