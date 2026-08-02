"""Tests for gleanchwah.core.thinking_chain — ThinkingChainEmitter."""

import time

import pytest

from gleanchwah.core.thinking_chain import (
    ThinkingChainEmitter,
    ThinkingEventType,
)


class FakeEventBus:
    """模拟 EventBus。"""

    def __init__(self):
        self.published = []

    def publish(self, topic, event):
        self.published.append((topic, event))


@pytest.fixture
def bus():
    return FakeEventBus()


@pytest.fixture
def emitter(bus):
    return ThinkingChainEmitter(bus)


# ── 任务生命周期 ─────────────────────────────────────────────────────────


def test_start_task_returns_id(emitter):
    task_id = emitter.start_task("测试任务")
    assert len(task_id) == 8
    assert emitter.task_id == task_id


def test_start_task_publishes_event(emitter, bus):
    emitter.start_task("测试")
    assert len(bus.published) == 1
    topic, event = bus.published[0]
    assert topic == "thinking_chain"
    assert event.event_type == ThinkingEventType.TASK_RECEIVED


def test_complete_task(emitter, bus):
    emitter.start_task("测试")
    emitter.complete_task("完成")
    events = [e for t, e in bus.published if e.event_type == ThinkingEventType.TASK_COMPLETED]
    assert len(events) == 1
    assert events[0].status == "success"


def test_fail_task(emitter, bus):
    emitter.start_task("测试")
    emitter.fail_task("网络错误")
    events = [e for t, e in bus.published if e.event_type == ThinkingEventType.TASK_FAILED]
    assert len(events) == 1
    assert events[0].status == "error"
    assert "网络错误" in events[0].detail


# ── 步骤事件 ─────────────────────────────────────────────────────────────


def test_emit_decomposition(emitter, bus):
    emitter.start_task("测试")
    emitter.emit_decomposition([{"action": "读取数据"}, {"action": "分析"}])
    events = [e for t, e in bus.published if e.event_type == ThinkingEventType.TASK_DECOMPOSED]
    assert len(events) == 1
    assert events[0].progress == (0, 2)


def test_emit_step_started(emitter, bus):
    emitter.start_task("测试")
    emitter.emit_step_started(1, "读取数据库")
    events = [e for t, e in bus.published if e.event_type == ThinkingEventType.STEP_STARTED]
    assert len(events) == 1
    assert events[0].step_id == 1


def test_emit_step_completed(emitter, bus):
    emitter.start_task("测试")
    emitter.emit_step_completed(1, 1500, "23条记录")
    events = [e for t, e in bus.published if e.event_type == ThinkingEventType.STEP_COMPLETED]
    assert len(events) == 1
    assert events[0].duration_ms == 1500
    assert events[0].status == "success"


def test_emit_step_failed(emitter, bus):
    emitter.start_task("测试")
    emitter.emit_step_failed(1, "数据库连接超时")
    events = [e for t, e in bus.published if e.event_type == ThinkingEventType.STEP_FAILED]
    assert len(events) == 1
    assert events[0].status == "error"


# ── 中间事件 ─────────────────────────────────────────────────────────────


def test_emit_thinking(emitter, bus):
    emitter.start_task("测试")
    emitter.emit_thinking("在考虑如何优化这句SQL")
    events = [e for t, e in bus.published if e.event_type == ThinkingEventType.THINKING]
    assert len(events) == 1


def test_emit_state_change(emitter, bus):
    emitter.start_task("测试")
    emitter.emit_state_change("PARSING", "DISPATCHING")
    events = [e for t, e in bus.published if e.event_type == ThinkingEventType.STATE_CHANGED]
    assert len(events) == 1
    assert "PARSING" in events[0].title


def test_emit_progress(emitter, bus):
    emitter.start_task("测试")
    emitter.emit_progress(3, 5)
    events = [e for t, e in bus.published if e.event_type == ThinkingEventType.PROGRESS]
    assert len(events) == 1
    assert events[0].progress == (3, 5)


# ── 状态查询 ─────────────────────────────────────────────────────────────


def test_events_list(emitter):
    emitter.start_task("测试")
    assert len(emitter.events) == 1
    emitter.emit_step_started(1, "step1")
    assert len(emitter.events) == 2


def test_step_count(emitter):
    emitter.start_task("测试")
    assert emitter.step_count == 0
    emitter.emit_step_started(1, "s1")
    emitter.emit_step_started(2, "s2")
    assert emitter.step_count == 2


def test_get_summary(emitter):
    emitter.start_task("测试")
    summary = emitter.get_summary()
    assert summary["events_count"] == 1
    assert summary["steps"] == 0
    assert "task_id" in summary


# ── 完整流程模拟 ─────────────────────────────────────────────────────────


def test_full_workflow(emitter, bus):
    """模拟一次完整的 Agent 任务执行流程。"""
    task_id = emitter.start_task("分析上周发货量")

    # 拆解
    emitter.emit_decomposition(
        [
            {"action": "查询数据库"},
            {"action": "生成图表"},
            {"action": "输出报告"},
        ]
    )

    # Step 1
    emitter.emit_step_started(1, "查询数据库")
    time.sleep(0.01)
    emitter.emit_step_completed(1, 50, "23条记录")

    # Step 2
    emitter.emit_step_started(2, "生成图表")
    emitter.emit_progress(1, 3)
    emitter.emit_thinking("对比去年同期数据...")
    time.sleep(0.01)
    emitter.emit_step_completed(2, 120, "柱状图生成完毕")

    # Step 3
    emitter.emit_step_started(3, "输出报告")
    emitter.emit_progress(2, 3)
    time.sleep(0.01)
    emitter.emit_state_change("EXECUTING", "COMPLETED")
    emitter.emit_step_completed(3, 80, "报告已生成")

    emitter.complete_task("发货量同比增长5%")

    # 验证
    assert emitter.task_id == task_id
    assert emitter.step_count == 3
    assert len(bus.published) >= 10  # 至少 10 个事件
    assert bus.published[-1][1].event_type == ThinkingEventType.TASK_COMPLETED
