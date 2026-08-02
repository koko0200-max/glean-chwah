"""测试 gleanchwah.core.exceptions — 统一异常体系。"""

from __future__ import annotations

import pytest

from gleanchwah.core.exceptions import (
    AgentBusyError,
    AgentRunError,
    AuthenticationError,
    AuthorizationError,
    ConfigurationError,
    DatabaseError,
    DocumentParseError,
    GleanChwahError,
    MemoryStoreError,
    ModelError,
    PluginSecurityError,
    QuotaExceededError,
    RateLimitError,
    SkillExecutionError,
    SkillNotFoundError,
    SkillValidationError,
    TenantNotFoundError,
    TokenExpiredError,
)

# ── 基类异常 ───────────────────────────────────────────────────────────────


def test_base_error_serializes_to_dict():
    """测试基类异常的序列化。"""
    err = GleanChwahError("发生错误", error_code="E999", details={"ctx": "test"})
    d = err.to_dict()
    assert d["error"] == "E999"
    assert d["message"] == "发生错误"
    assert d["details"]["ctx"] == "test"


def test_base_error_default_code():
    """测试默认错误码。"""
    err = GleanChwahError("boom")
    assert err.error_code == "E000"
    assert err.details == {}


def test_base_error_is_exception():
    """测试基类是 Exception 的子类。"""
    assert issubclass(GleanChwahError, Exception)


# ── Agent/Runtime 异常 ─────────────────────────────────────────────────────


def test_agent_run_error():
    """测试 AgentRunError。"""
    err = AgentRunError("任务执行失败", details={"task_id": "t1"})
    assert err.error_code == "E100"
    assert err.details["task_id"] == "t1"


def test_agent_busy_error_with_id():
    """测试 AgentBusyError 携带 agent_id。"""
    err = AgentBusyError(agent_id="agent-001")
    assert err.error_code == "E101"
    assert err.details["agent_id"] == "agent-001"
    assert "agent-001" in err.message


def test_agent_busy_error_without_id():
    """测试 AgentBusyError 不指定 agent_id。"""
    err = AgentBusyError()
    assert "already running" in err.message.lower()


def test_configuration_error():
    """测试 ConfigurationError。"""
    err = ConfigurationError("缺少 API Key", key="api_key")
    assert err.error_code == "E200"
    assert err.details["key"] == "api_key"


def test_model_error():
    """测试 ModelError。"""
    err = ModelError("请求超时", provider="openai", model="gpt-4")
    assert err.error_code == "E300"
    assert err.details["provider"] == "openai"
    assert err.details["model"] == "gpt-4"


def test_rate_limit_error():
    """测试 RateLimitError。"""
    err = RateLimitError(retry_after=30.0)
    assert err.error_code == "E301"
    assert err.details["retry_after"] == 30.0
    assert "30s" in err.message


# ── 技能异常 ───────────────────────────────────────────────────────────────


def test_skill_not_found_error():
    """测试 SkillNotFoundError。"""
    err = SkillNotFoundError("web_search")
    assert err.error_code == "E400"
    assert err.details["skill"] == "web_search"


def test_skill_execution_error():
    """测试 SkillExecutionError。"""
    err = SkillExecutionError("db_query", original="Permission denied")
    assert err.error_code == "E401"
    assert err.details["skill"] == "db_query"
    assert "Permission denied" in err.details["original_error"]


def test_skill_validation_error():
    """测试 SkillValidationError。"""
    err = SkillValidationError("db_query", reason="缺少必需参数")
    assert err.error_code == "E402"
    assert err.details["reason"] == "缺少必需参数"


# ── 存储异常 ───────────────────────────────────────────────────────────────


def test_memory_store_error():
    """测试 MemoryStoreError。"""
    err = MemoryStoreError("无法写入记忆")
    assert err.error_code == "E500"


def test_database_error():
    """测试 DatabaseError。"""
    err = DatabaseError("连接失败")
    assert err.error_code == "E501"


# ── 安全异常 ───────────────────────────────────────────────────────────────


def test_authentication_error():
    """测试 AuthenticationError。"""
    err = AuthenticationError()
    assert err.error_code == "E600"
    assert "Authentication" in err.message


def test_authorization_error_with_resource():
    """测试 AuthorizationError 携带资源信息。"""
    err = AuthorizationError(resource="secrets.db", action="read")
    assert err.error_code == "E601"
    assert err.details["resource"] == "secrets.db"
    assert "read" in err.message
    assert "secrets.db" in err.message


def test_authorization_error_default():
    """测试 AuthorizationError 默认消息。"""
    err = AuthorizationError()
    assert "denied" in err.message.lower()


def test_token_expired_error():
    """测试 TokenExpiredError。"""
    err = TokenExpiredError()
    assert isinstance(err, AuthenticationError)
    assert "expired" in err.message.lower()


def test_plugin_security_error():
    """测试 PluginSecurityError。"""
    err = PluginSecurityError("dangerous-plugin", stage="signature")
    assert err.error_code == "E700"
    assert err.details["plugin"] == "dangerous-plugin"
    assert err.details["stage"] == "signature"


# ── 企业异常 ───────────────────────────────────────────────────────────────


def test_quota_exceeded_error():
    """测试 QuotaExceededError。"""
    err = QuotaExceededError(used=1000, limit=500)
    assert err.error_code == "E800"
    assert err.details["used"] == 1000
    assert err.details["limit"] == 500


def test_tenant_not_found_error():
    """测试 TenantNotFoundError。"""
    err = TenantNotFoundError(tenant_id="tenant-xyz")
    assert err.error_code == "E801"
    assert err.details["tenant_id"] == "tenant-xyz"


# ── 文档异常 ───────────────────────────────────────────────────────────────


def test_document_parse_error():
    """测试 DocumentParseError。"""
    err = DocumentParseError(path="/tmp/doc.pdf", reason="格式不支持")
    assert err.error_code == "E900"
    assert err.details["path"] == "/tmp/doc.pdf"
    assert "格式不支持" in err.message


def test_document_parse_error_no_reason():
    """测试 DocumentParseError 无具体原因。"""
    err = DocumentParseError()
    assert "parse error" in err.message.lower()


# ── 继承关系 ───────────────────────────────────────────────────────────────


def test_all_errors_inherit_from_base():
    """测试所有 Gleanchwah 异常都继承自 GleanChwahError。"""
    all_errors = [
        AgentRunError("e"),
        AgentBusyError(),
        ConfigurationError("e"),
        ModelError("e"),
        RateLimitError(),
        SkillNotFoundError("e"),
        SkillExecutionError("e"),
        SkillValidationError("e"),
        MemoryStoreError("e"),
        DatabaseError("e"),
        AuthenticationError(),
        AuthorizationError(),
        TokenExpiredError(),
        PluginSecurityError("e"),
        QuotaExceededError(),
        TenantNotFoundError(),
        DocumentParseError(),
    ]
    for err in all_errors:
        assert isinstance(err, GleanChwahError), f"{type(err).__name__} 应继承 GleanChwahError"


# ── 用于 pytest.raises ─────────────────────────────────────────────────────


def test_can_catch_base_for_all():
    """测试用一个 except GleanChwahError 能捕获所有子类异常。"""

    def raise_agent_busy():
        raise AgentBusyError("agent-x")

    with pytest.raises(GleanChwahError):
        raise_agent_busy()
