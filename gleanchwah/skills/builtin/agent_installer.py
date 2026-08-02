"""agent_installer - Agent安装管理器Skill.

参考竞品 Dify/Coze 的Agent市场安装能力，提供:
  1. 从注册表搜索和安装Agent
  2. Agent依赖解析和验证
  3. Agent配置模板生成
  4. 已安装Agent的更新/卸载/列表
"""

skill_meta = {
    "name": "agent_installer",
    "description": "Install, update, and manage agents from registry",
    "category": "dev",
    "version": "1.0.0",
}

import json  # noqa: E402
from dataclasses import dataclass  # noqa: E402
from pathlib import Path  # noqa: E402

_AGENT_REGISTRY: dict[str, dict] = {
    "code-reviewer": {
        "name": "code-reviewer",
        "description": "AI code review agent with multi-language support",
        "version": "1.2.0",
        "author": "community",
        "dependencies": ["ruff", "mypy"],
        "config": {"languages": ["python", "javascript", "typescript"], "strict": True},
    },
    "data-analyst": {
        "name": "data-analyst",
        "description": "Data analysis agent with visualization",
        "version": "2.0.0",
        "author": "community",
        "dependencies": ["pandas", "matplotlib"],
        "config": {"chart_engine": "matplotlib", "max_rows": 10000},
    },
    "doc-writer": {
        "name": "doc-writer",
        "description": "Technical documentation writer",
        "version": "1.0.0",
        "author": "community",
        "dependencies": [],
        "config": {"format": "markdown", "template": "default"},
    },
    "test-generator": {
        "name": "test-generator",
        "description": "Automatic test case generation",
        "version": "1.5.0",
        "author": "community",
        "dependencies": ["pytest"],
        "config": {"framework": "pytest", "coverage_target": 0.8},
    },
    "api-tester": {
        "name": "api-tester",
        "description": "API testing and validation agent",
        "version": "1.1.0",
        "author": "community",
        "dependencies": ["httpx"],
        "config": {"timeout": 30, "retry": 3},
    },
}


@dataclass
class InstallResult:
    """安装结果."""

    agent_name: str
    success: bool
    message: str
    version: str = ""
    installed_path: str = ""


def _get_install_dir() -> Path:
    return Path.home() / ".gleanchwah" / "agents"


def _load_installed() -> dict[str, dict]:
    manifest = _get_install_dir() / "manifest.json"
    if manifest.exists():
        return json.loads(manifest.read_text(encoding="utf-8"))
    return {}


def _save_installed(installed: dict[str, dict]) -> None:
    install_dir = _get_install_dir()
    install_dir.mkdir(parents=True, exist_ok=True)
    manifest = install_dir / "manifest.json"
    manifest.write_text(json.dumps(installed, indent=2), encoding="utf-8")


async def execute(args: dict, context: dict) -> str:
    action = args.get("action", "list")
    try:
        if action == "search":
            return _action_search(args)
        if action == "list":
            return _action_list()
        if action == "install":
            return _action_install(args)
        if action == "uninstall":
            return _action_uninstall(args)
        if action == "update":
            return _action_update(args)
        if action == "info":
            return _action_info(args)
        return (
            f"Unknown action '{action}'. Supported: search, list, install, uninstall, update, info"
        )
    except Exception as e:
        return f"Agent installer error: {e}"


def _action_search(args: dict) -> str:
    query = args.get("query", "").lower()
    results = []
    for name, info in _AGENT_REGISTRY.items():
        text = f"{name} {info['description']}".lower()
        if not query or query in text:
            results.append(f"  {name} v{info['version']}: {info['description']}")
    return f"Found {len(results)} agents:\n" + "\n".join(results)


def _action_list() -> str:
    installed = _load_installed()
    if not installed:
        return "No agents installed. Use 'search' to find available agents."
    lines = []
    for name, info in installed.items():
        lines.append(f"  {name} v{info.get('version', '?')}: {info.get('description', '')}")
    return f"Installed agents ({len(installed)}):\n" + "\n".join(lines)


def _action_install(args: dict) -> str:
    agent_name = args.get("name", args.get("agent", ""))
    version = args.get("version", "")
    config = args.get("config", {})
    if not agent_name:
        return "Error: 'name' required"
    if agent_name not in _AGENT_REGISTRY:
        available = ", ".join(_AGENT_REGISTRY.keys())
        return f"Agent '{agent_name}' not found. Available: {available}"

    info = _AGENT_REGISTRY[agent_name]
    target_version = version or info["version"]
    installed = _load_installed()

    install_dir = _get_install_dir()
    agent_dir = install_dir / agent_name
    agent_dir.mkdir(parents=True, exist_ok=True)

    merged_config = {**info.get("config", {}), **config}
    agent_data = {
        "name": agent_name,
        "version": target_version,
        "description": info["description"],
        "dependencies": info.get("dependencies", []),
        "config": merged_config,
        "installed_from": "registry",
    }
    (agent_dir / "agent.json").write_text(json.dumps(agent_data, indent=2), encoding="utf-8")

    installed[agent_name] = agent_data
    _save_installed(installed)

    deps = info.get("dependencies", [])
    dep_note = f" (dependencies: {', '.join(deps)})" if deps else ""
    return f"Installed agent '{agent_name}' v{target_version}{dep_note}\nConfig: {json.dumps(merged_config)}"


def _action_uninstall(args: dict) -> str:
    agent_name = args.get("name", args.get("agent", ""))
    if not agent_name:
        return "Error: 'name' required"
    installed = _load_installed()
    if agent_name not in installed:
        return f"Agent '{agent_name}' is not installed"

    agent_dir = _get_install_dir() / agent_name
    if agent_dir.exists():
        import shutil

        shutil.rmtree(agent_dir, ignore_errors=True)

    del installed[agent_name]
    _save_installed(installed)
    return f"Uninstalled agent '{agent_name}'"


def _action_update(args: dict) -> str:
    agent_name = args.get("name", args.get("agent", ""))
    if not agent_name:
        return "Error: 'name' required"
    installed = _load_installed()
    if agent_name not in installed:
        return f"Agent '{agent_name}' is not installed"
    if agent_name not in _AGENT_REGISTRY:
        return f"Agent '{agent_name}' not found in registry"

    registry_info = _AGENT_REGISTRY[agent_name]
    current_version = installed[agent_name].get("version", "")
    latest_version = registry_info["version"]

    if current_version == latest_version:
        return f"Agent '{agent_name}' is already up to date (v{current_version})"

    installed[agent_name]["version"] = latest_version
    installed[agent_name]["description"] = registry_info["description"]
    _save_installed(installed)
    return f"Updated agent '{agent_name}': v{current_version} → v{latest_version}"


def _action_info(args: dict) -> str:
    agent_name = args.get("name", args.get("agent", ""))
    if not agent_name:
        return "Error: 'name' required"
    installed = _load_installed()
    if agent_name in installed:
        return json.dumps(installed[agent_name], indent=2)
    if agent_name in _AGENT_REGISTRY:
        return json.dumps(_AGENT_REGISTRY[agent_name], indent=2)
    return f"Agent '{agent_name}' not found"
