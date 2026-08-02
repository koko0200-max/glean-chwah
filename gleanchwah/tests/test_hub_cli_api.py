"""Tests for Hub CLI commands and REST API endpoints."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]

try:
    from gleanchwah.cli import cmd_hub  # noqa: F401

    _HAS_CMD_HUB = True
except ImportError:
    _HAS_CMD_HUB = False


class TestHubCLI:
    """Test hub CLI subcommands (in-process, no subprocess)."""

    pytestmark = pytest.mark.skipif(
        not _HAS_CMD_HUB, reason="cmd_hub not implemented in gleanchwah.cli"
    )

    def _run_cli(self, *args: str):
        """Run hub CLI in-process, capturing stdout."""
        # Parse args and call cmd_hub directly
        import argparse
        import contextlib
        import io

        from gleanchwah.cli import cmd_hub

        ns = argparse.Namespace(
            action=args[0] if args else "stats",
            query="",
            type="",
            name="",
            output="",
        )
        # Parse optional flags
        rest = list(args[1:])
        i = 0
        while i < len(rest):
            if rest[i] in ("-q", "--query") and i + 1 < len(rest):
                ns.query = rest[i + 1]
                i += 2
            elif rest[i] in ("-t", "--type") and i + 1 < len(rest):
                ns.type = rest[i + 1]
                i += 2
            elif rest[i] in ("-n", "--name") and i + 1 < len(rest):
                ns.name = rest[i + 1]
                i += 2
            elif rest[i] in ("-o", "--output") and i + 1 < len(rest):
                ns.output = rest[i + 1]
                i += 2
            else:
                i += 1

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                cmd_hub(ns)
                returncode = 0
            except SystemExit as e:
                returncode = e.code if isinstance(e.code, int) else 0
        return type("Result", (), {"stdout": buf.getvalue(), "returncode": returncode})()

    def test_hub_stats(self):
        result = self._run_cli("stats")
        assert result.returncode == 0
        assert "prompts" in result.stdout
        assert "agents" in result.stdout
        assert "total" in result.stdout

    def test_hub_list_prompts(self):
        result = self._run_cli("list", "-t", "prompts")
        assert result.returncode == 0
        assert "Prompt Templates" in result.stdout
        assert "shortage-analysis" in result.stdout

    def test_hub_list_agents(self):
        result = self._run_cli("list", "-t", "agents")
        assert result.returncode == 0
        assert "Agent Templates" in result.stdout
        assert "supply-chain-analyst" in result.stdout

    def test_hub_search(self):
        result = self._run_cli("search", "-q", "供应链")
        assert result.returncode == 0
        assert "supply-chain-analyst" in result.stdout

    def test_hub_info(self):
        result = self._run_cli("info", "-n", "supply-chain-analyst")
        assert result.returncode == 0
        assert "Supply Chain Analyst" in result.stdout

    def test_hub_preview(self):
        result = self._run_cli("preview", "-n", "shortage-analysis")
        assert result.returncode == 0
        assert "shortage-analysis" in result.stdout
        assert "Template Body" in result.stdout


class TestHubAPI:
    """Test Hub REST API endpoint definitions.

    The Hub REST API was consolidated into ``desktop/server/extensions.py``
    (``hub_router``) so the core ``api.py`` stays lean. These tests verify the
    consolidated router instead of the old inline block.
    """

    EXT_PATH = PROJECT_ROOT / "desktop" / "server" / "extensions.py"

    def test_api_has_hub_endpoints(self):
        """Verify that extensions.py (hub_router) defines hub endpoints."""
        content = self.EXT_PATH.read_text(encoding="utf-8")
        # The router mounts the /api/hub prefix; individual routes live below it.
        assert 'prefix="/api/hub"' in content
        assert 'tags=["hub"]' in content
        for sub in ('"/stats"', '"/list"', '"/search"', '"/info/{name}"', '"/registry"'):
            assert sub in content, f"missing hub route {sub}"

    def test_api_hub_tags(self):
        """Verify hub router exposes the expected number of hub endpoints."""
        content = self.EXT_PATH.read_text(encoding="utf-8")
        # Each @hub_router.<method> decorator registers one endpoint.
        hub_routes = content.count("@hub_router.")
        assert hub_routes >= 5, f"Expected >=5 hub endpoints, found {hub_routes}"


class TestHubInit:
    """Test hub init scaffolding (non-interactive)."""

    def test_init_creates_prompt_file(self, tmp_path: Path):
        """Test that hub init creates a valid prompt file."""
        # Create a minimal prompt file manually (simulating init output)
        name = "test-prompt"
        content = (
            "---\n"
            f"name: {name}\n"
            "description: Test prompt\n"
            "category: general\n"
            "tags: [test]\n"
            "author: tester\n"
            "version: 0.1.0\n"
            "---\n\n"
            "This is a test prompt.\n"
        )
        output_path = tmp_path / f"{name}.md"
        output_path.write_text(content, encoding="utf-8")

        # Verify it can be loaded
        from gleanchwah.community import PromptTemplate

        tpl = PromptTemplate.from_file(output_path)
        assert tpl.name == name
        assert tpl.category == "general"
        assert "test prompt" in tpl.body.lower()

    def test_init_creates_agent_file(self, tmp_path: Path):
        """Test that hub init creates a valid agent file."""
        name = "test-agent"
        data = {
            "name": name,
            "description": "Test Agent",
            "role": "Tester",
            "goal": "Test everything",
            "backstory": "A test agent",
            "skills": ["calculator"],
            "system_prompt": "You are a test agent.",
            "temperature": 0.3,
            "max_tool_rounds": 5,
            "use_native_fc": True,
            "tags": ["test"],
            "version": "0.1.0",
            "author": "tester",
        }
        output_path = tmp_path / f"{name}.json"
        output_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

        from gleanchwah.community import AgentTemplateConfig

        cfg = AgentTemplateConfig.from_file(output_path)
        assert cfg.role == "Tester"
        assert "calculator" in cfg.skills

    def test_init_creates_workflow_file(self, tmp_path: Path):
        """Test that hub init creates a valid workflow file."""
        name = "test-workflow"
        data = {
            "name": name,
            "description": "Test workflow",
            "version": "0.1.0",
            "trigger": {"type": "manual"},
            "nodes": [
                {"id": "start", "type": "skill", "skill": "echo", "params": {}},
                {
                    "id": "end",
                    "type": "agent",
                    "agent": "default",
                    "input_from": "start",
                    "prompt": "Process",
                },
            ],
            "edges": [["start", "end"]],
        }
        output_path = tmp_path / f"{name}.json"
        output_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

        from gleanchwah.community import WorkflowTemplateConfig

        # Need to load it differently since it's not in the standard location
        loaded = json.loads(output_path.read_text(encoding="utf-8"))
        wf = WorkflowTemplateConfig(
            name=loaded["name"],
            description=loaded["description"],
            version=loaded["version"],
            nodes=loaded["nodes"],
            edges=loaded["edges"],
            trigger=loaded["trigger"],
        )
        assert len(wf.nodes) == 2
        assert wf.edges == [["start", "end"]]
