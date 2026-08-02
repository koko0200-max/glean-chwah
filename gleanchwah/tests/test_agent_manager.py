"""测试 gleanchwah.core.agent_manager — 多Agent配置管理器。"""

from __future__ import annotations

from pathlib import Path

import pytest

from gleanchwah.types import AgentConfig


@pytest.fixture
def tmp_db_path(tmp_path):
    """临时数据库路径。"""
    return str(tmp_path / "agents.db")


@pytest.fixture
def sample_config():
    """示例 AgentConfig。"""
    return AgentConfig(
        id="test-agent-1",
        name="测试Agent",
        model="deepseek-v4-flash",
        model_provider="deepseek",
        system_prompt="You are a test agent.",
        skills=["web_search", "calculator"],
        expert_kit="developer",
        role="coder",
        capabilities=["python", "debugging"],
        workspace="./test-workspace",
        temperature=0.5,
        max_tokens=2048,
        learning_enabled=True,
    )


# ── 初始化 ────────────────────────────────────────────────────────────────


def test_create_manager(tmp_db_path):
    """测试创建 AgentManager 实例。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    assert mgr is not None
    assert mgr.current_agent is None
    mgr.close()


def test_manager_creates_db_dir(tmp_path):
    """测试自动创建数据库目录。"""
    from gleanchwah.core.agent_manager import AgentManager

    db_path = str(tmp_path / "subdir" / "agents.db")
    mgr = AgentManager(db_path=db_path)
    assert Path(tmp_path / "subdir").exists()
    mgr.close()


# ── CRUD: 创建 ────────────────────────────────────────────────────────────


def test_create_agent(tmp_db_path, sample_config):
    """测试创建新 Agent 配置。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    result = mgr.create(sample_config)
    assert result.id == sample_config.id
    assert result.name == sample_config.name
    mgr.close()


def test_create_agent_auto_generates_id(tmp_db_path):
    """测试自动生成 Agent ID（当 ID 为空时）。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    config = AgentConfig(id="", name="auto-id-agent")
    result = mgr.create(config)
    assert result.id
    assert len(result.id) == 12  # uuid4 hex[:12]
    mgr.close()


def test_create_duplicate_id_raises(tmp_db_path, sample_config):
    """测试重复创建相同 ID 的 Agent 抛出 ValueError。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    mgr.create(sample_config)
    with pytest.raises(ValueError, match="already exists"):
        mgr.create(sample_config)
    mgr.close()


# ── CRUD: 查询 ────────────────────────────────────────────────────────────


def test_get_existing_agent(tmp_db_path, sample_config):
    """测试获取已存在的 Agent。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    mgr.create(sample_config)
    agent = mgr.get("test-agent-1")
    assert agent is not None
    assert agent.name == "测试Agent"
    mgr.close()


def test_get_nonexistent_agent(tmp_db_path):
    """测试获取不存在的 Agent 返回 None。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    assert mgr.get("nonexistent") is None
    mgr.close()


def test_list_all_agents(tmp_db_path):
    """测试列出所有 Agent 配置。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    mgr.create(AgentConfig(id="a1", name="Agent1"))
    mgr.create(AgentConfig(id="a2", name="Agent2"))
    agents = mgr.list()
    assert len(agents) == 2
    names = {a.name for a in agents}
    assert "Agent1" in names
    assert "Agent2" in names
    mgr.close()


# ── CRUD: 更新 ────────────────────────────────────────────────────────────


def test_update_agent_name(tmp_db_path, sample_config):
    """测试更新 Agent 名称。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    mgr.create(sample_config)

    updated = AgentConfig(
        id="test-agent-1",
        name="改名后的Agent",
        model="deepseek-v4-pro",
    )
    result = mgr.update("test-agent-1", updated)
    assert result is not None
    assert result.name == "改名后的Agent"
    assert result.model == "deepseek-v4-pro"
    mgr.close()


def test_update_nonexistent_agent(tmp_db_path):
    """测试更新不存在的 Agent 返回 None。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    result = mgr.update("nonexistent", AgentConfig(id="nonexistent"))
    assert result is None
    mgr.close()


def test_update_preserves_unchanged_fields(tmp_db_path, sample_config):
    """测试更新只修改指定的字段，其他字段保持不变。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    mgr.create(sample_config)

    updated = AgentConfig(
        id="test-agent-1",
        name="new-name",
    )
    result = mgr.update("test-agent-1", updated)
    assert result.name == "new-name"
    assert result.temperature == 0.5  # 保持不变
    assert result.skills == sample_config.skills  # 保持不变
    mgr.close()


# ── CRUD: 删除 ────────────────────────────────────────────────────────────


def test_delete_agent(tmp_db_path, sample_config):
    """测试删除 Agent。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    mgr.create(sample_config)
    assert mgr.delete("test-agent-1") is True
    assert mgr.get("test-agent-1") is None
    mgr.close()


def test_delete_nonexistent_agent(tmp_db_path):
    """测试删除不存在的 Agent 返回 False。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    assert mgr.delete("nonexistent") is False
    mgr.close()


def test_delete_current_agent_resets_current(tmp_db_path, sample_config):
    """测试删除当前活跃 Agent 后 current_agent 变为 None。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    mgr.create(sample_config)
    mgr.switch("test-agent-1")
    assert mgr.current_agent is not None
    mgr.delete("test-agent-1")
    assert mgr.current_agent is None
    mgr.close()


# ── 切换 ──────────────────────────────────────────────────────────────────


def test_switch_agent(tmp_db_path, sample_config):
    """测试切换当前活跃 Agent。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    mgr.create(sample_config)
    result = mgr.switch("test-agent-1")
    assert result is not None
    assert mgr.current_agent.id == "test-agent-1"
    mgr.close()


def test_switch_to_nonexistent_agent(tmp_db_path):
    """测试切换到不存在的 Agent 返回 None。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    result = mgr.switch("nonexistent")
    assert result is None
    assert mgr.current_agent is None
    mgr.close()


# ── 搜索 ──────────────────────────────────────────────────────────────────


def test_find_by_role(tmp_db_path):
    """测试按角色搜索 Agent。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    mgr.create(AgentConfig(id="a1", name="Coder", role="coder"))
    mgr.create(AgentConfig(id="a2", name="Analyst", role="analyst"))
    mgr.create(AgentConfig(id="a3", name="Senior Coder", role="coder"))

    coders = mgr.find_by_role("coder")
    assert len(coders) == 2
    mgr.close()


def test_find_by_capability(tmp_db_path):
    """测试按能力关键词搜索 Agent。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    mgr.create(AgentConfig(id="a1", name="Coder", capabilities=["python", "js"]))
    mgr.create(AgentConfig(id="a2", name="Analyst", capabilities=["sql", "excel"]))

    python_agents = mgr.find_by_capability("python")
    assert len(python_agents) == 1
    assert python_agents[0].name == "Coder"
    mgr.close()


def test_find_by_capability_skill_match(tmp_db_path):
    """测试按能力搜索同时匹配 skill 名称。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    mgr.create(AgentConfig(id="a1", name="Web", skills=["web_search", "scraper"]))

    web_agents = mgr.find_by_capability("web_search")
    assert len(web_agents) == 1
    mgr.close()


# ── 持久化 ────────────────────────────────────────────────────────────────


def test_agents_persisted_across_sessions(tmp_db_path, sample_config):
    """测试 Agent 配置在关闭后重新打开数据库时仍然存在。"""
    from gleanchwah.core.agent_manager import AgentManager

    mgr1 = AgentManager(db_path=tmp_db_path)
    mgr1.create(sample_config)
    mgr1.close()

    mgr2 = AgentManager(db_path=tmp_db_path)
    agent = mgr2.get("test-agent-1")
    assert agent is not None
    assert agent.name == "测试Agent"
    assert agent.skills == ["web_search", "calculator"]
    mgr2.close()


# ── Schema 迁移 ───────────────────────────────────────────────────────────


def test_migrate_schema_adds_columns(tmp_db_path):
    """测试数据表 schema 迁移添加缺失的列。"""
    import sqlite3

    # 创建旧版数据库（缺少 role 和 capabilities 列）
    conn = sqlite3.connect(tmp_db_path)
    conn.execute("CREATE TABLE IF NOT EXISTS agent_configs (id TEXT PRIMARY KEY)")
    conn.commit()
    conn.close()

    from gleanchwah.core.agent_manager import AgentManager

    mgr = AgentManager(db_path=tmp_db_path)
    # 迁移后应该能正常工作
    config = AgentConfig(id="migrated", name="Migrated")
    mgr.create(config)
    assert mgr.get("migrated") is not None
    mgr.close()
