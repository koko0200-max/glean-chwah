"""测试 gleanchwah.core.event_bus — 发布/订阅事件总线。"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from gleanchwah.types import Event


@pytest.fixture
def bus():
    """创建全新 EventBus 实例。"""
    from gleanchwah.core.event_bus import EventBus

    return EventBus()


@pytest.fixture
def sample_event():
    """创建示例事件。"""
    return Event(type="test.event", data={"key": "value"})


# ── 订阅管理 ──────────────────────────────────────────────────────────────


def test_subscribe_handler(bus):
    """测试订阅事件处理器。"""
    handler = MagicMock()
    bus.subscribe("test.event", handler)
    assert len(bus._handlers["test.event"]) == 1


def test_subscribe_multiple_handlers_same_event(bus):
    """测试同一事件类型注册多个处理器。"""
    h1 = MagicMock()
    h2 = MagicMock()
    bus.subscribe("test.event", h1)
    bus.subscribe("test.event", h2)
    assert len(bus._handlers["test.event"]) == 2


def test_unsubscribe_handler(bus):
    """测试取消订阅。"""
    handler = MagicMock()
    bus.subscribe("test.event", handler)
    bus.unsubscribe("test.event", handler)
    assert handler not in bus._handlers["test.event"]


def test_unsubscribe_nonexistent_handler_raises(bus):
    """测试取消未注册的处理器抛出 ValueError。"""
    handler = MagicMock()
    with pytest.raises(ValueError):
        bus.unsubscribe("test.event", handler)


# ── 发布 ──────────────────────────────────────────────────────────────────


def test_publish_calls_handler(bus, sample_event):
    """测试发布事件时调用已注册的处理器。"""
    handler = MagicMock()
    bus.subscribe("test.event", handler)
    bus.publish(sample_event)
    handler.assert_called_once_with(sample_event)


def test_publish_wildcard_handler(bus, sample_event):
    """测试通配符 '*' 处理器接收所有事件。"""
    handler = MagicMock()
    bus.subscribe("*", handler)
    bus.publish(sample_event)
    handler.assert_called_once_with(sample_event)


def test_publish_only_calls_matching_handlers(bus):
    """测试只调用匹配事件类型的处理器。"""
    h1 = MagicMock()
    h2 = MagicMock()
    bus.subscribe("event.a", h1)
    bus.subscribe("event.b", h2)
    bus.publish(Event(type="event.a", data={}))
    h1.assert_called_once()
    h2.assert_not_called()


def test_publish_handler_error_does_not_block_others(bus, sample_event):
    """测试一个处理器出错不影响其他处理器执行。"""
    failing = MagicMock(side_effect=RuntimeError("boom"))
    succeeding = MagicMock()

    bus.subscribe("test.event", failing)
    bus.subscribe("test.event", succeeding)
    bus.publish(sample_event)
    # 失败处理器被调用（并吞掉异常），成功处理器也被调用
    failing.assert_called_once()
    succeeding.assert_called_once()


# ── 拦截器 ────────────────────────────────────────────────────────────────


def test_before_interceptor_modifies_event(bus, sample_event):
    """测试 before 拦截器修改事件。"""

    def interceptor(event):
        event.data["intercepted"] = True
        return event

    bus.add_before_interceptor(interceptor)
    handler = MagicMock()
    bus.subscribe("test.event", handler)
    bus.publish(sample_event)

    called_event = handler.call_args[0][0]
    assert called_event.data.get("intercepted") is True


def test_before_interceptor_returns_none_drops_event(bus, sample_event):
    """测试 before 拦截器返回 None 时丢弃事件。"""

    def interceptor(event):
        return None

    bus.add_before_interceptor(interceptor)
    handler = MagicMock()
    bus.subscribe("test.event", handler)
    bus.publish(sample_event)
    handler.assert_not_called()


def test_after_interceptor_called(bus, sample_event):
    """测试 after 拦截器在处理器之后被调用。"""
    interceptor = MagicMock(return_value=sample_event)
    bus.add_after_interceptor(interceptor)
    bus.publish(sample_event)
    interceptor.assert_called_once()


def test_remove_before_interceptor(bus):
    """测试移除 before 拦截器。"""
    interceptor = MagicMock()
    bus.add_before_interceptor(interceptor)
    assert len(bus._before_interceptors) == 1
    bus.remove_before_interceptor(interceptor)
    assert len(bus._before_interceptors) == 0


def test_remove_after_interceptor(bus):
    """测试移除 after 拦截器。"""
    interceptor = MagicMock()
    bus.add_after_interceptor(interceptor)
    assert len(bus._after_interceptors) == 1
    bus.remove_after_interceptor(interceptor)
    assert len(bus._after_interceptors) == 0


def test_interceptor_error_does_not_crash(bus, sample_event):
    """测试拦截器抛出异常不影响事件分发。"""

    def bad_interceptor(event):
        raise RuntimeError("interceptor crash")

    bus.add_before_interceptor(bad_interceptor)
    handler = MagicMock()
    bus.subscribe("test.event", handler)
    # 不应抛出异常
    bus.publish(sample_event)
    handler.assert_called_once()


# ── 线程安全 ──────────────────────────────────────────────────────────────


def test_concurrent_subscribe_publish(bus):
    """测试并发订阅和发布的基本安全性。"""
    import threading

    errors = []

    def worker(worker_id):
        try:
            h = MagicMock()
            event_type = f"event.thread_{worker_id}"
            bus.subscribe(event_type, h)
            bus.publish(Event(type=event_type, data={"worker": worker_id}))
            h.assert_called_once()
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(errors) == 0


# ── 边界条件 ──────────────────────────────────────────────────────────────


def test_publish_with_no_handlers(bus, sample_event):
    """测试发布事件时没有处理器也不会出错。"""
    bus.publish(sample_event)  # 不应抛出异常


def test_subscribe_multiple_types(bus):
    """测试同一处理器注册到多个事件类型。"""
    h = MagicMock()
    bus.subscribe("event.a", h)
    bus.subscribe("event.b", h)
    bus.publish(Event(type="event.a", data={}))
    bus.publish(Event(type="event.b", data={}))
    assert h.call_count == 2
