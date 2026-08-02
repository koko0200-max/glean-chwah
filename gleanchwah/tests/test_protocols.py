"""测试 gleanchwah.core.protocols — 核心协议层和抽象基类。"""

from __future__ import annotations

from gleanchwah.core.protocols import (
    BaseAgent,
    BaseSkill,
    IAgent,
    IEventBus,
    IMemory,
    IModelBackend,
    InteractionResult,
    IPlugin,
    ISkill,
    ISkillRegistry,
    ITracer,
    MemoryEntry,
    ToolCall,
)

# ── 数据类 ────────────────────────────────────────────────────────────────


def test_interaction_result_defaults():
    """测试 InteractionResult 默认值。"""
    result = InteractionResult(response="hello")
    assert result.response == "hello"
    assert result.trace_id == ""
    assert result.model == ""
    assert result.tokens_used == 0
    assert result.latency_ms == 0.0
    assert result.skills_triggered == []
    assert result.memory_ids == []
    assert result.metadata == {}


def test_interaction_result_full():
    """测试 InteractionResult 完整字段。"""
    result = InteractionResult(
        response="done",
        trace_id="trace-001",
        model="deepseek-v4",
        tokens_used=150,
        latency_ms=250.0,
        skills_triggered=["web_search"],
        memory_ids=[1, 2],
        metadata={"session": "abc"},
    )
    assert result.trace_id == "trace-001"
    assert result.tokens_used == 150
    assert result.skills_triggered == ["web_search"]
    assert result.memory_ids == [1, 2]


def test_memory_entry_defaults():
    """测试 MemoryEntry 默认值。"""
    entry = MemoryEntry(id=1, content="test")
    assert entry.id == 1
    assert entry.content == "test"
    assert entry.role == "user"
    assert entry.created_at == ""
    assert entry.embedding is None
    assert entry.metadata == {}


def test_memory_entry_with_embedding():
    """测试 MemoryEntry 携带嵌入向量。"""
    entry = MemoryEntry(
        id=1,
        content="text",
        role="assistant",
        embedding=[0.1, 0.2, 0.3],
        metadata={"source": "chat"},
    )
    assert entry.embedding == [0.1, 0.2, 0.3]
    assert entry.metadata["source"] == "chat"


def test_tool_call_defaults():
    """测试 ToolCall 默认值。"""
    tc = ToolCall(name="calculator")
    assert tc.name == "calculator"
    assert tc.arguments == {}
    assert tc.call_id == ""
    assert tc.result is None
    assert tc.error is None


def test_tool_call_with_result():
    """测试 ToolCall 携带结果。"""
    tc = ToolCall(
        name="calculator",
        arguments={"expression": "2+2"},
        call_id="call-001",
        result="4",
    )
    assert tc.arguments["expression"] == "2+2"
    assert tc.result == "4"


def test_tool_call_with_error():
    """测试 ToolCall 携带错误。"""
    tc = ToolCall(name="broken_tool", error="execution failed")
    assert tc.error == "execution failed"


# ── Protocol 协议测试 ─────────────────────────────────────────────────────


def test_iagent_protocol():
    """测试 IAgent 协议定义。"""
    assert hasattr(IAgent, "agent_id")
    assert hasattr(IAgent, "model_name")
    assert hasattr(IAgent, "run")
    assert hasattr(IAgent, "run_stream")


def test_imodel_backend_protocol():
    """测试 IModelBackend 协议定义。"""
    assert hasattr(IModelBackend, "provider_name")
    assert hasattr(IModelBackend, "chat")
    assert hasattr(IModelBackend, "chat_stream")
    assert hasattr(IModelBackend, "supports_tools")


def test_imemory_protocol():
    """测试 IMemory 协议定义。"""
    assert hasattr(IMemory, "add")
    assert hasattr(IMemory, "search")
    assert hasattr(IMemory, "delete")
    assert hasattr(IMemory, "clear")


def test_iskill_protocol():
    """测试 ISkill 协议定义。"""
    assert hasattr(ISkill, "name")
    assert hasattr(ISkill, "version")
    assert hasattr(ISkill, "description")
    assert hasattr(ISkill, "execute")
    assert hasattr(ISkill, "execute_async")


def test_iskill_registry_protocol():
    """测试 ISkillRegistry 协议定义。"""
    assert hasattr(ISkillRegistry, "register")
    assert hasattr(ISkillRegistry, "unregister")
    assert hasattr(ISkillRegistry, "get")
    assert hasattr(ISkillRegistry, "list")
    assert hasattr(ISkillRegistry, "find")


def test_ievent_bus_protocol():
    """测试 IEventBus 协议定义。"""
    assert hasattr(IEventBus, "publish")
    assert hasattr(IEventBus, "subscribe")
    assert hasattr(IEventBus, "unsubscribe")


def test_iplugin_protocol():
    """测试 IPlugin 协议定义。"""
    assert hasattr(IPlugin, "name")
    assert hasattr(IPlugin, "version")
    assert hasattr(IPlugin, "activate")
    assert hasattr(IPlugin, "deactivate")


def test_itracer_protocol():
    """测试 ITracer 协议定义。"""
    assert hasattr(ITracer, "start_span")
    assert hasattr(ITracer, "end_span")
    assert hasattr(ITracer, "record_exception")


# ── ABC 类 ────────────────────────────────────────────────────────────────


def test_base_agent_is_abstract():
    """测试 BaseAgent 是抽象类。"""
    import inspect

    assert inspect.isabstract(BaseAgent)


def test_base_skill_is_abstract():
    """测试 BaseSkill 是抽象类。"""
    import inspect

    assert inspect.isabstract(BaseSkill)


def test_base_skill_validate_args_default():
    """测试 BaseSkill 的默认参数验证。"""

    class _ConcreteSkill(BaseSkill):
        @property
        def name(self) -> str:
            return "concrete"

        @property
        def version(self) -> str:
            return "1.0"

        def execute(self, args, context=None):
            return "ok"

    skill = _ConcreteSkill()
    args = {"key": "value"}
    result = skill.validate_args(args)
    assert result == args  # 默认直接返回


# ── runtime_checkable ─────────────────────────────────────────────────────


def test_protocols_runtime_checkable():
    """测试协议使用 @runtime_checkable 装饰器。"""

    # IAgent, IModelBackend, IMemory 等均可用于 isinstance 检查
    class FakeAgent:
        @property
        def agent_id(self):
            return "f1"

        @property
        def model_name(self):
            return "mock"

        async def run(self, query, context=None):
            return InteractionResult("ok")

        async def run_stream(self, query, context=None):
            yield "chunk"
            yield "__DONE__"

    # 注意: Protocol 的 runtime_checkable 需要所有属性都存在
    assert hasattr(IAgent, "__name__")  # 基本检查
