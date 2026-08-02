"""GleanChwah Hub — 社区生态 Python API。

提供 Prompt Gallery、Agent Template、Workflow Template、Skill Pack
和 MCP Server Directory 的加载、搜索和实例化能力。

灵感来源：
- LangChain Hub: 提示词模板发现与复用
- CrewAI: 角色驱动 Agent 模板
- Dify Marketplace: 工作流模板 + CLI 市场
- ComfyUI: 技能包打包 + 版本化
- MCP 生态: 标准工具协议目录
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_HUB_ROOT = Path(__file__).resolve().parents[2] / "community"
_PromptSearchList = list[dict[str, str]]


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Parse YAML frontmatter (--- delimited) into a dict + body."""
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    block = text[3:end].strip("\n")
    fm: dict[str, str] = {}
    for line in block.splitlines():
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        fm[key.strip()] = value.strip().strip('"').strip("'")
    return fm, text[end + 4 :].strip("\n")


@dataclass
class PromptTemplate:
    """A community-shared prompt template."""

    name: str
    description: str
    category: str
    body: str
    tags: list[str] = field(default_factory=list)
    author: str = ""
    version: str = "0.1.0"

    def render(self, **kwargs: Any) -> str:
        """Render the prompt body with the given variables."""
        rendered = self.body
        for key, value in kwargs.items():
            rendered = rendered.replace(f"{{{key}}}", str(value))
        return rendered

    @classmethod
    def from_file(cls, path: Path) -> PromptTemplate:
        text = path.read_text(encoding="utf-8")
        fm, body = _parse_frontmatter(text)
        return cls(
            name=fm.get("name", path.stem),
            description=fm.get("description", ""),
            category=fm.get("category", "uncategorized"),
            body=body,
            tags=[t.strip() for t in fm.get("tags", "").strip("[]").split(",") if t.strip()],
            author=fm.get("author", ""),
            version=fm.get("version", "0.1.0"),
        )


class PromptGallery:
    """Browse and load community prompt templates (LangChain Hub style)."""

    def __init__(self, root: Path | None = None) -> None:
        self._root = root or (_HUB_ROOT / "prompts")

    def list(self, category: str | None = None) -> list[dict[str, str]]:
        """List all available prompts, optionally filtered by category."""
        results: list[dict[str, str]] = []
        if not self._root.exists():
            return results
        for path in sorted(self._root.rglob("*.md")):
            if path.name == "README.md":
                continue
            text = path.read_text(encoding="utf-8")
            fm, _ = _parse_frontmatter(text)
            if category and fm.get("category") != category:
                continue
            results.append(
                {
                    "name": fm.get("name", path.stem),
                    "description": fm.get("description", ""),
                    "category": fm.get("category", ""),
                    "tags": fm.get("tags", ""),
                    "path": str(path.relative_to(self._root)),
                }
            )
        return results

    def load(self, name: str) -> PromptTemplate:
        """Load a prompt template by name."""
        for path in self._root.rglob("*.md"):
            if path.name == "README.md":
                continue
            text = path.read_text(encoding="utf-8")
            fm, _ = _parse_frontmatter(text)
            if fm.get("name") == name or path.stem == name:
                return PromptTemplate.from_file(path)
        raise KeyError(f"Prompt template '{name}' not found")

    def search(self, keyword: str) -> _PromptSearchList:
        """Search prompts by keyword in name/description/tags."""
        keyword_lower = keyword.lower()
        return [
            p
            for p in self.list()
            if keyword_lower in p["name"].lower()
            or keyword_lower in p["description"].lower()
            or keyword_lower in p.get("tags", "").lower()
        ]


@dataclass
class AgentTemplateConfig:
    """A pre-built Agent configuration (CrewAI role-driven style)."""

    name: str
    description: str
    role: str
    goal: str
    backstory: str
    skills: list[str]
    system_prompt: str
    temperature: float = 0.3
    max_tool_rounds: int = 5
    use_native_fc: bool = True
    tags: list[str] = field(default_factory=list)
    version: str = "0.1.0"
    author: str = ""

    def to_agent_config(self) -> dict[str, Any]:
        """Convert to UnifiedAgent config dict."""
        return {
            "name": self.name,
            "system_prompt": self.system_prompt,
            "temperature": self.temperature,
            "max_tool_rounds": self.max_tool_rounds,
            "use_native_fc": self.use_native_fc,
            "enabled_skills": self.skills,
        }

    @classmethod
    def from_file(cls, path: Path) -> AgentTemplateConfig:
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(**{k: data[k] for k in cls.__dataclass_fields__ if k in data})


class AgentTemplate:
    """Browse and load pre-built Agent templates (CrewAI style)."""

    def __init__(self, root: Path | None = None) -> None:
        self._root = root or (_HUB_ROOT / "agents")

    def list(self) -> list[dict[str, str]]:
        results: list[dict[str, str]] = []
        if not self._root.exists():
            return results
        for path in sorted(self._root.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            results.append(
                {
                    "name": data.get("name", path.stem),
                    "description": data.get("description", ""),
                    "role": data.get("role", ""),
                    "tags": ", ".join(data.get("tags", [])),
                }
            )
        return results

    def load(self, name: str) -> AgentTemplateConfig:
        path = self._root / f"{name}.json"
        if path.exists():
            return AgentTemplateConfig.from_file(path)
        raise KeyError(f"Agent template '{name}' not found")


@dataclass
class WorkflowTemplateConfig:
    """A pre-built workflow definition (Dify style)."""

    name: str
    description: str
    version: str
    nodes: list[dict[str, Any]]
    edges: list[list[str]]
    trigger: dict[str, Any] = field(default_factory=lambda: {"type": "manual"})


class WorkflowTemplate:
    """Browse and load workflow templates (Dify style)."""

    def __init__(self, root: Path | None = None) -> None:
        self._root = root or (_HUB_ROOT / "workflows")

    def list(self) -> list[dict[str, str]]:
        results: list[dict[str, str]] = []
        if not self._root.exists():
            return results
        for path in sorted(self._root.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            results.append(
                {
                    "name": data.get("name", path.stem),
                    "description": data.get("description", ""),
                    "nodes": str(len(data.get("nodes", []))),
                    "trigger": data.get("trigger", {}).get("type", "manual"),
                }
            )
        return results

    def load(self, name: str) -> WorkflowTemplateConfig:
        path = self._root / f"{name}.json"
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            return WorkflowTemplateConfig(
                name=data["name"],
                description=data.get("description", ""),
                version=data.get("version", "0.1.0"),
                nodes=data.get("nodes", []),
                edges=data.get("edges", []),
                trigger=data.get("trigger", {"type": "manual"}),
            )
        raise KeyError(f"Workflow template '{name}' not found")


class SkillPackManager:
    """Manage skill packs (ComfyUI Custom Nodes style)."""

    def __init__(self, root: Path | None = None) -> None:
        self._root = root or (_HUB_ROOT / "packs")

    def list(self) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        if not self._root.exists():
            return results
        for path in sorted(self._root.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            results.append(
                {
                    "name": data.get("name", path.stem),
                    "description": data.get("description", ""),
                    "skills": len(data.get("skills", [])),
                    "agents": len(data.get("agents", [])),
                    "workflows": len(data.get("workflows", [])),
                }
            )
        return results

    def load(self, name: str) -> dict[str, Any]:
        path = self._root / f"{name}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        raise KeyError(f"Skill pack '{name}' not found")


class MCPServerDirectory:
    """Browse pre-configured MCP servers."""

    def __init__(self, root: Path | None = None) -> None:
        self._root = root or (_HUB_ROOT / "mcp-servers")

    def list(self) -> list[dict[str, str]]:
        results: list[dict[str, str]] = []
        if not self._root.exists():
            return results
        for path in sorted(self._root.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            results.append(
                {
                    "name": data.get("name", path.stem),
                    "description": data.get("description", ""),
                    "transport": data.get("transport", "stdio"),
                    "tools": ", ".join(data.get("tools", [])),
                }
            )
        return results

    def load(self, name: str) -> dict[str, Any]:
        path = self._root / f"{name}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        raise KeyError(f"MCP server config '{name}' not found")


class Hub:
    """Unified entry point for the GleanChwah community ecosystem.

    Combines PromptGallery, AgentTemplate, WorkflowTemplate,
    SkillPackManager, and MCPServerDirectory.
    """

    def __init__(self, root: Path | None = None) -> None:
        self._root = root or _HUB_ROOT
        self.prompts = PromptGallery(self._root / "prompts")
        self.agents = AgentTemplate(self._root / "agents")
        self.workflows = WorkflowTemplate(self._root / "workflows")
        self.packs = SkillPackManager(self._root / "packs")
        self.mcp_servers = MCPServerDirectory(self._root / "mcp-servers")

    def stats(self) -> dict[str, int]:
        """Return ecosystem statistics."""
        return {
            "prompts": len(self.prompts.list()),
            "agents": len(self.agents.list()),
            "workflows": len(self.workflows.list()),
            "packs": len(self.packs.list()),
            "mcp_servers": len(self.mcp_servers.list()),
        }

    def search(self, keyword: str) -> dict[str, Any]:
        """Search across all ecosystem resources."""
        return {
            "prompts": self.prompts.search(keyword),
            "agents": [
                a
                for a in self.agents.list()
                if keyword.lower() in a["name"].lower()
                or keyword.lower() in a["description"].lower()
            ],
            "workflows": [
                w
                for w in self.workflows.list()
                if keyword.lower() in w["name"].lower()
                or keyword.lower() in w["description"].lower()
            ],
            "packs": [
                p
                for p in self.packs.list()
                if keyword.lower() in p["name"].lower()
                or keyword.lower() in p["description"].lower()
            ],
            "mcp_servers": [
                m
                for m in self.mcp_servers.list()
                if keyword.lower() in m["name"].lower()
                or keyword.lower() in m["description"].lower()
            ],
        }


__all__ = [
    "Hub",
    "PromptGallery",
    "PromptTemplate",
    "AgentTemplate",
    "AgentTemplateConfig",
    "WorkflowTemplate",
    "WorkflowTemplateConfig",
    "SkillPackManager",
    "MCPServerDirectory",
]
