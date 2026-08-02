"""agent.py 补充测试 — 覆盖未充分测试的分支和边界条件。"""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from gleanchwah.core.agent import (
    AgentResult,
    UnifiedAgent,
    _build_messages,
    _make_execution_trace,
    _search_memories,
)
from gleanchwah.types import (
    AgentConfig,
    ExecutionTrace,
    Message,
    MessageRole,
    ToolCall,
)

# ── Fixtures ───────────────────────────────────────────────────────────


@pytest.fixture
def mock_config():
    """模拟 AgentConfig。"""
    cfg = MagicMock(spec=AgentConfig)
    cfg.id = "test-agent"
    cfg.system_prompt = "You are a helpful assistant."
    cfg.model_provider = "deepseek"
    cfg.model = "deepseek-v4-flash"
    cfg.temperature = 0.7
    cfg.max_tokens = 4096
    cfg.skills = ["calculator", "web_search"]
    cfg.learning_enabled = False
    cfg.use_native_fc = False
    cfg.max_tool_rounds = 5
    return cfg


@pytest.fixture
def mock_model_factory():
    """模拟 ModelFactory。"""
    mf = MagicMock()
    mf.chat = AsyncMock(return_value="Here is the answer.")
    mf.last_usage = {"total_tokens": 100}
    return mf


@pytest.fixture
def mock_memory():
    """模拟 UnifiedMemory。"""
    mem = MagicMock()
    mem.search.return_value = []
    mem.ingest.return_value = 1
    return mem


@pytest.fixture
def mock_skills():
    """模拟 SkillSystem。"""
    skills = MagicMock()
    skills.list.return_value = []
    return skills


@pytest.fixture
def mock_event_bus():
    """模拟 EventBus。"""
    return MagicMock()


@pytest.fixture
def agent(mock_config, mock_model_factory, mock_memory, mock_skills, mock_event_bus):
    """创建 UnifiedAgent 实例。"""
    return UnifiedAgent(
        config=mock_config,
        model_factory=mock_model_factory,
        memory=mock_memory,
        skills=mock_skills,
        event_bus=mock_event_bus,
    )


# ── _search_memories ──────────────────────────────────────────────────


class TestSearchMemories:
    """测试 _search_memories 辅助函数。"""

    def test_search_memories_success(self):
        """正常搜索应返回结果。"""
        mem = MagicMock()
        mem.search.return_value = [MagicMock(content="result1")]
        results = _search_memories(mem, "query")
        assert len(results) == 1

    def test_search_memories_failure_graceful(self):
        """搜索失败应返回空列表而非异常。"""
        mem = MagicMock()
        mem.search.side_effect = Exception("DB error")
        results = _search_memories(mem, "query")
        assert results == []

    def test_search_memories_custom_top_k(self):
        """自定义 top_k。"""
        mem = MagicMock()
        mem.search.return_value = []
        _search_memories(mem, "q", top_k=5)
        mem.search.assert_called_with("q", top_k=5)


# ── _build_messages ───────────────────────────────────────────────────


class TestBuildMessages:
    """测试 _build_messages 辅助函数。"""

    def test_build_messages_basic(self):
        """基本消息构建。"""
        messages = _build_messages("You are helpful.", [], "Hello")
        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert messages[1]["role"] == "user"
        assert messages[1]["content"] == "Hello"

    def test_build_messages_with_history(self):
        """含历史消息的构建。"""
        history = [
            Message(role=MessageRole.user, content="prev q"),
            Message(role=MessageRole.assistant, content="prev a"),
        ]
        messages = _build_messages("system", history, "new q")
        assert len(messages) == 4

    def test_build_messages_max_turns_truncation(self):
        """历史截断。"""
        history = [Message(role=MessageRole.user, content=f"msg{i}") for i in range(20)]
        messages = _build_messages("s", history, "q", max_turns=3)
        # system + summary + 3 history + user = 6
        assert len(messages) <= 6


# ── _make_execution_trace ─────────────────────────────────────────────


class TestMakeExecutionTrace:
    """测试 _make_execution_trace 辅助函数。"""

    def test_make_execution_trace_success(self):
        """成功执行追踪。"""
        start = datetime.now()
        trace = _make_execution_trace("q", "response", [], start, 100, "model")
        assert isinstance(trace, ExecutionTrace)
        assert trace.query == "q"
        assert trace.response == "response"
        assert trace.tokens_used == 100
        assert trace.model == "model"

    def test_make_execution_trace_with_error(self):
        """含错误的执行追踪。"""
        start = datetime.now()
        trace = _make_execution_trace("q", "", [], start, 0, "model", error="crash")
        assert trace.error == "crash"

    def test_make_execution_trace_with_tool_calls(self):
        """含工具调用的执行追踪。"""
        start = datetime.now()
        tc = ToolCall(id="t1", name="calc", arguments={"a": 1})
        tc.result = "2"
        trace = _make_execution_trace("q", "r", [tc], start, 50, "model")
        assert trace.success is True

    def test_make_execution_trace_tool_call_with_error(self):
        """工具调用含错误。"""
        start = datetime.now()
        tc = ToolCall(id="t1", name="calc", arguments={})
        tc.error = "failed"
        trace = _make_execution_trace("q", "r", [tc], start, 50, "model")
        assert trace.success is False


# ── 工具选择控制 ──────────────────────────────────────────────────────


class TestToolChoiceControl:
    """测试 force_tool / reset_tool_choice / disable_tools。"""

    def test_force_tool(self, agent, mock_config):
        """force_tool 设置 tool_choice。"""
        agent.force_tool("calculator")
        assert mock_config.tool_choice["type"] == "function"
        assert mock_config.tool_choice["function"]["name"] == "calculator"

    def test_reset_tool_choice(self, agent, mock_config):
        """reset_tool_choice 设为 auto。"""
        agent.reset_tool_choice()
        assert mock_config.tool_choice == "auto"

    def test_disable_tools(self, agent, mock_config):
        """disable_tools 设为 none。"""
        agent.disable_tools()
        assert mock_config.tool_choice == "none"


# ── 对话历史 ──────────────────────────────────────────────────────────


class TestHistory:
    """测试对话历史管理。"""

    def test_reset_history(self, agent):
        """reset_history 清空历史。"""
        agent._history.append(Message(role=MessageRole.user, content="test"))
        agent.reset_history()
        assert len(agent._history) == 0

    def test_history_property_returns_copy(self, agent):
        """history 属性返回副本。"""
        agent._history.append(Message(role=MessageRole.user, content="a"))
        h = agent.history
        assert len(h) == 1
        h.clear()
        assert len(agent._history) == 1  # 原始未被修改


# ── _clean_response_for_history ───────────────────────────────────────


class TestCleanResponse:
    """测试 _clean_response_for_history。"""

    def test_clean_removes_tool_blocks(self, agent):
        """移除 tool 代码块。"""
        text = "Hello\n```tool\ncalculator\n{}\n```\nWorld"
        result = agent._clean_response_for_history(text, [])
        assert "```" not in result
        assert "Hello" in result
        assert "World" in result

    def test_clean_appends_tool_results(self, agent):
        """追加工具调用结果摘要。"""
        tc = ToolCall(id="t1", name="calc", arguments={})
        tc.result = "42"
        result = agent._clean_response_for_history("text", [tc])
        assert "[calc: 42]" in result

    def test_clean_appends_tool_errors(self, agent):
        """追加工具调用错误摘要。"""
        tc = ToolCall(id="t1", name="calc", arguments={})
        tc.error = "timeout"
        result = agent._clean_response_for_history("text", [tc])
        assert "[calc: ERROR - timeout]" in result


# ── _build_system_prompt ──────────────────────────────────────────────


class TestBuildSystemPrompt:
    """测试系统提示构建。"""

    def test_build_basic_prompt(self, agent, mock_config):
        """基本系统提示。"""
        prompt = agent._build_system_prompt([], None)
        assert mock_config.system_prompt in prompt

    def test_build_prompt_with_context(self, agent):
        """含上下文的系统提示。"""
        prompt = agent._build_system_prompt([], {"user_name": "test"})
        assert "user_name" in prompt

    def test_build_prompt_with_memories(self, agent):
        """含记忆的系统提示。"""
        mem = MagicMock(content="Important note from past")
        prompt = agent._build_system_prompt([mem], None)
        assert "Important note" in prompt

    def test_build_prompt_with_active_skills(self, agent, mock_skills):
        """含活跃技能的系统提示。"""
        skill = MagicMock()
        skill.name = "calculator"
        skill.description = "Performs calculations"
        skill.state.value = "active"
        mock_skills.list.return_value = [skill]
        prompt = agent._build_system_prompt([], None)
        assert "calculator" in prompt

    def test_build_prompt_with_native_fc(self, agent, mock_config):
        """native_fc 模式下不包含文本工具调用指南。"""
        mock_config.use_native_fc = True
        prompt = agent._build_system_prompt([], None)
        assert "Response Format" not in prompt


# ── _parse_tool_calls ────────────────────────────────────────────────


class TestParseToolCalls:
    """测试工具调用解析。"""

    def test_parse_single_tool_call(self, agent):
        """解析单个工具调用。"""
        text = '```tool\ncalculator\n{"expr": "2+2"}\n```'
        calls = agent._parse_tool_calls(text)
        assert len(calls) == 1
        assert calls[0].name == "calculator"
        assert calls[0].arguments == {"expr": "2+2"}

    def test_parse_single_line_tool_call(self, agent):
        """解析单行工具调用。"""
        text = '```tool calculator {"expr": "2+2"}```'
        calls = agent._parse_tool_calls(text)
        assert len(calls) == 1
        assert calls[0].name == "calculator"

    def test_parse_multiple_tool_calls(self, agent):
        """解析多个工具调用。"""
        text = (
            '```tool\ncalculator\n{"expr": "2+2"}\n```\n```tool\nweb_search\n{"query": "news"}\n```'
        )
        calls = agent._parse_tool_calls(text)
        assert len(calls) == 2

    def test_parse_no_tool_calls(self, agent):
        """无工具调用时返回空列表。"""
        calls = agent._parse_tool_calls("Just a normal answer.")
        assert calls == []

    def test_parse_invalid_json_args(self, agent):
        """无法解析 JSON 参数时使用 raw。"""
        text = "```tool\ncalculator\nnot json\n```"
        calls = agent._parse_tool_calls(text)
        assert len(calls) == 1
        assert calls[0].name == "calculator"

    def test_parse_empty_tool_block(self, agent):
        """空 tool 代码块被忽略。"""
        text = "```tool\n```"
        calls = agent._parse_tool_calls(text)
        assert calls == []


# ── _prepare/_finalize ───────────────────────────────────────────────


class TestPrepareFinalize:
    """测试 pre-flight 和 post-flight。"""

    def test_prepare_raises_when_running(self, agent):
        """正在运行时再次 prepare 应抛 RuntimeError。"""
        agent._running = True
        with pytest.raises(RuntimeError):
            agent._prepare("test", None)

    def test_prepare_sets_running_flag(self, agent):
        """prepare 应设置 _running=True。"""
        agent._running = False
        agent._prepare("test", None)
        assert agent._running is True

    def test_finalize_sets_agent_result(self, agent, mock_config):
        """finalize 返回 AgentResult。"""
        start = datetime.now()
        result = agent._finalize("q", "response", [], start, 50, "trace123")
        assert isinstance(result, AgentResult)
        assert result.response == "response"


# ── 边界条件 ───────────────────────────────────────────────────────────


class TestAgentEdgeCases:
    """agent.py 的边界条件。"""

    def test_model_label(self, agent):
        """_model_label 返回 model 信息。"""
        label = agent._model_label()
        assert "deepseek" in label

    def test_clean_response_no_tool_blocks(self, agent):
        """无 tool 代码块时原样返回。"""
        text = "Plain response"
        result = agent._clean_response_for_history(text, [])
        assert result == text

    def test_publish_event_no_event_bus(self, agent):
        """无 event_bus 时不报错。"""
        agent.event_bus = None
        agent._publish_event("test", {"key": "val"})

    def test_update_history(self, agent):
        """_update_history 添加消息。"""
        agent._update_history("q", "a")
        assert len(agent._history) == 2
        assert agent._history[0].role == MessageRole.user
        assert agent._history[1].role == MessageRole.assistant

    def test_publish_interaction_end(self, agent):
        """_publish_interaction_end 发送事件。"""
        trace = MagicMock(spec=ExecutionTrace)
        trace.success = True
        agent._publish_interaction_end("trace1", trace)
        agent.event_bus.publish.assert_called()

    @pytest.mark.asyncio
    async def test_llm_chat_success(self, agent, mock_model_factory):
        """LLM chat 成功。"""
        mock_model_factory.chat.return_value = "response"
        mock_model_factory.last_usage = {"total_tokens": 50}
        text, tokens = await agent._llm_chat([{"role": "user", "content": "hi"}])
        assert text == "response"
        assert tokens == 50

    @pytest.mark.asyncio
    async def test_llm_chat_failure(self, agent, mock_model_factory):
        """LLM chat 失败应传播异常。"""
        mock_model_factory.chat.side_effect = RuntimeError("LLM down")
        with pytest.raises(RuntimeError):
            await agent._llm_chat([{"role": "user", "content": "hi"}])

    def test_ingest_memory_no_memory(self, agent):
        """无 memory 时 _ingest_memory 返回 None。"""
        agent.memory = None
        result = agent._ingest_memory("q", "r")
        assert result is None

    def test_ingest_memory_success(self, agent):
        """成功存入 memory。"""
        result = agent._ingest_memory("q", "r")
        assert result == 1
