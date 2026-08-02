"""Skill scaffolding — generate a new skill package from a template.

This powers:
    gleanchwah skill init <name>            # local scaffold
    gleanchwah hub submit <path>            # validate + register

Pure stdlib, no network.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_SKILL_TEMPLATE = """---
name: {name}
version: 0.1.0
description: {description}
category: {category}
author: {author}
license: MIT
---

# {name}

{description}

## Usage

Describe how this skill is invoked, what arguments it accepts, and
what it returns.
"""

_SKILL_PY_TEMPLATE = '''"""Skill: {name}.

Auto-generated scaffold. Implement the ``execute`` coroutine below.
"""

from __future__ import annotations

from typing import Any

skill_meta = {{
    "name": "{name}",
    "description": "{description}",
    "category": "{category}",
    "version": "0.1.0",
}}


async def execute(args: dict, context: dict) -> str:
    """Execute the skill.

    Args:
        args: Skill arguments passed by the orchestrator.
        context: Runtime context (logger, memory, llm, ...).

    Returns:
        A human-readable result string.
    """
    logger = context.get("logger")
    if logger:
        logger.info("[{name}] invoked with %s", args)
    # TODO: implement skill logic
    return f"[{name}] received args: {{args}}"
'''

_README_TEMPLATE = """# {name}

> {description}

- **Category:** {category}
- **Version:** 0.1.0
- **Author:** {author}

## Install

```bash
gleanchwah skill install {name}
```

## Test

```bash
gleanchwah skill test {name}
```
"""


def scaffold_skill(
    name: str,
    target_dir: Path,
    *,
    description: str = "",
    category: str = "custom",
    author: str = "",
    overwrite: bool = False,
) -> Path:
    """Create a skill package skeleton under ``target_dir/<name>/``.

    Returns the created skill directory path.
    """
    name = name.strip().replace(" ", "_").replace("-", "_")
    if not name.isidentifier():
        raise ValueError(f"invalid skill name: {name!r} (use letters/digits/underscore)")
    description = description or f"A skill named {name}."
    skill_dir = Path(target_dir) / name
    if skill_dir.exists() and not overwrite:
        raise FileExistsError(f"skill directory already exists: {skill_dir}")
    skill_dir.mkdir(parents=True, exist_ok=True)

    (skill_dir / "SKILL.md").write_text(
        _SKILL_TEMPLATE.format(
            name=name, description=description, category=category, author=author
        ),
        encoding="utf-8",
    )
    (skill_dir / "skill.py").write_text(
        _SKILL_PY_TEMPLATE.format(name=name, description=description, category=category),
        encoding="utf-8",
    )
    (skill_dir / "README.md").write_text(
        _README_TEMPLATE.format(
            name=name, description=description, category=category, author=author
        ),
        encoding="utf-8",
    )
    (skill_dir / "meta.json").write_text(
        json.dumps(
            {
                "name": name,
                "version": "0.1.0",
                "description": description,
                "category": category,
                "author": author,
                "license": "MIT",
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return skill_dir


def render_entry_from_skill(skill_dir: Path) -> dict[str, Any]:
    """Build a registry.json entry dict from a scaffolded skill directory."""
    meta_path = skill_dir / "meta.json"
    if meta_path.exists():
        data = json.loads(meta_path.read_text(encoding="utf-8"))
    else:
        data = {"name": skill_dir.name, "version": "0.1.0", "description": "", "category": "custom"}
    # Point source_url at a relative path so it works offline
    data.setdefault("source_url", f"file://{skill_dir.resolve()}")
    data.setdefault("skill_file", "SKILL.md")
    return data
