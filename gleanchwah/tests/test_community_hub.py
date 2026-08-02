"""Tests for the GleanChwah community Hub ecosystem."""

from __future__ import annotations

import json
from pathlib import Path

from gleanchwah.community import (
    AgentTemplate,
    Hub,
    MCPServerDirectory,
    PromptGallery,
    SkillPackManager,
    WorkflowTemplate,
)
from gleanchwah.community.registry import validate_registry

COMMUNITY_ROOT = Path(__file__).resolve().parents[2] / "community"


class TestPromptGallery:
    """PromptGallery tests (LangChain Hub style)."""

    def test_list_returns_templates(self):
        gallery = PromptGallery(COMMUNITY_ROOT / "prompts")
        prompts = gallery.list()
        assert len(prompts) >= 10, f"Expected >=10 prompts, got {len(prompts)}"

    def test_list_filter_by_category(self):
        gallery = PromptGallery(COMMUNITY_ROOT / "prompts")
        supply_chain = gallery.list(category="supply-chain")
        assert len(supply_chain) >= 3
        assert all(p["category"] == "supply-chain" for p in supply_chain)

    def test_load_by_name(self):
        gallery = PromptGallery(COMMUNITY_ROOT / "prompts")
        tpl = gallery.load("shortage-analysis")
        assert tpl.name == "shortage-analysis"
        assert "供应链" in tpl.description or "缺货" in tpl.description

    def test_render_with_variables(self):
        gallery = PromptGallery(COMMUNITY_ROOT / "prompts")
        tpl = gallery.load("shortage-analysis")
        rendered = tpl.render(product="电池组A", warehouse="广东仓", days=30)
        assert "电池组A" in rendered
        assert "广东仓" in rendered
        assert "30" in rendered

    def test_search_by_keyword(self):
        gallery = PromptGallery(COMMUNITY_ROOT / "prompts")
        results = gallery.search("SQL")
        assert len(results) >= 1
        assert any("sql" in r["name"].lower() for r in results)


class TestAgentTemplate:
    """AgentTemplate tests (CrewAI style)."""

    def test_list_returns_agents(self):
        mgr = AgentTemplate(COMMUNITY_ROOT / "agents")
        agents = mgr.list()
        assert len(agents) >= 5, f"Expected >=5 agents, got {len(agents)}"

    def test_load_supply_chain_analyst(self):
        mgr = AgentTemplate(COMMUNITY_ROOT / "agents")
        cfg = mgr.load("supply-chain-analyst")
        assert cfg.role == "Supply Chain Analyst"
        assert "db_query" in cfg.skills
        assert cfg.use_native_fc is True

    def test_to_agent_config(self):
        mgr = AgentTemplate(COMMUNITY_ROOT / "agents")
        cfg = mgr.load("data-scientist")
        agent_config = cfg.to_agent_config()
        assert agent_config["name"] == "data-scientist"
        assert "temperature" in agent_config
        assert "enabled_skills" in agent_config


class TestWorkflowTemplate:
    """WorkflowTemplate tests (Dify style)."""

    def test_list_returns_workflows(self):
        mgr = WorkflowTemplate(COMMUNITY_ROOT / "workflows")
        workflows = mgr.list()
        assert len(workflows) >= 4, f"Expected >=4 workflows, got {len(workflows)}"

    def test_load_daily_shortage_report(self):
        mgr = WorkflowTemplate(COMMUNITY_ROOT / "workflows")
        wf = mgr.load("daily-shortage-report")
        assert wf.name == "daily-shortage-report"
        assert len(wf.nodes) >= 5
        assert len(wf.edges) >= 5
        assert wf.trigger["type"] == "schedule"

    def test_workflow_has_valid_edges(self):
        mgr = WorkflowTemplate(COMMUNITY_ROOT / "workflows")
        wf = mgr.load("data-quality-pipeline")
        node_ids = {n["id"] for n in wf.nodes}
        for edge in wf.edges:
            assert edge[0] in node_ids, f"Edge source '{edge[0]}' not in nodes"
            assert edge[1] in node_ids, f"Edge target '{edge[1]}' not in nodes"


class TestSkillPackManager:
    """SkillPackManager tests (ComfyUI style)."""

    def test_list_returns_packs(self):
        mgr = SkillPackManager(COMMUNITY_ROOT / "packs")
        packs = mgr.list()
        assert len(packs) >= 3, f"Expected >=3 packs, got {len(packs)}"

    def test_load_supply_chain_pack(self):
        mgr = SkillPackManager(COMMUNITY_ROOT / "packs")
        pack = mgr.load("supply-chain-pack")
        assert "db_query" in pack["skills"]
        assert "supply-chain-analyst" in pack["agents"]
        assert len(pack["workflows"]) >= 2


class TestMCPServerDirectory:
    """MCPServerDirectory tests."""

    def test_list_returns_servers(self):
        mgr = MCPServerDirectory(COMMUNITY_ROOT / "mcp-servers")
        servers = mgr.list()
        assert len(servers) >= 5, f"Expected >=5 servers, got {len(servers)}"

    def test_load_filesystem_server(self):
        mgr = MCPServerDirectory(COMMUNITY_ROOT / "mcp-servers")
        config = mgr.load("filesystem")
        assert config["transport"] == "stdio"
        assert "read_file" in config["tools"]


class TestHub:
    """Unified Hub entry point tests."""

    def test_stats(self):
        hub = Hub(COMMUNITY_ROOT)
        stats = hub.stats()
        assert stats["prompts"] >= 10
        assert stats["agents"] >= 5
        assert stats["workflows"] >= 4
        assert stats["packs"] >= 3
        assert stats["mcp_servers"] >= 5

    def test_search_across_all(self):
        hub = Hub(COMMUNITY_ROOT)
        results = hub.search("供应链")
        assert len(results["prompts"]) >= 1
        assert len(results["agents"]) >= 1
        assert len(results["packs"]) >= 1


class TestRegistryValidation:
    """Registry.json validation tests."""

    def test_registry_is_valid(self):
        reg_path = COMMUNITY_ROOT / "registry.json"
        report = validate_registry(reg_path, check_skill_files=False)
        assert report.ok, f"Registry validation failed: {report.as_text()}"

    def test_registry_has_entries(self):
        reg_path = COMMUNITY_ROOT / "registry.json"
        data = json.loads(reg_path.read_text(encoding="utf-8"))
        assert len(data["skills"]) >= 15, f"Expected >=15 skills, got {len(data['skills'])}"

    def test_registry_entries_have_required_fields(self):
        reg_path = COMMUNITY_ROOT / "registry.json"
        data = json.loads(reg_path.read_text(encoding="utf-8"))
        for skill in data["skills"]:
            assert "name" in skill
            assert "version" in skill
            assert "description" in skill
            assert "source_url" in skill
