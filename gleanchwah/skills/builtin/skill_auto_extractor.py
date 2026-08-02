"""skill_auto_extractor — 任务完成后自动沉淀为可复用Skill.

对标WorkBuddy「技能自动沉淀」杀手锏：
完成复杂任务后自动生成 SKILL.md，下次直接复用。

工作流程:
1. 监听任务完成事件 (RunTrace 完成)
2. 提取工具调用序列 (tool_calls)
3. 归纳为可复用的 Skill 模板
4. 生成 SKILL.md + skill.py + tests/test_skill.py
5. 存储到 skills/crystallized/ 供后续复用

Usage::

    extractor = SkillAutoExtractor()
    skill_md = extractor.extract_from_trace(trace)
    extractor.save_skill(skill_md, name="weekly-report")
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class SkillTemplate:
    """提取出的Skill模板."""

    name: str
    description: str
    tool_sequence: list[str] = field(default_factory=list)
    input_pattern: dict[str, Any] = field(default_factory=dict)
    output_pattern: dict[str, Any] = field(default_factory=dict)
    frequency: int = 1
    avg_duration_ms: float = 0.0
    success_rate: float = 1.0
    source_traces: list[str] = field(default_factory=list)
    created_at: str = ""

    def to_markdown(self) -> str:
        """生成SKILL.md格式文档."""
        lines = [
            f"# {self.name}",
            "",
            f"> Auto-extracted skill (used {self.frequency} times, success rate {self.success_rate:.0%})",
            "",
            "## Description",
            "",
            self.description,
            "",
            "## Tool Sequence",
            "",
        ]
        for i, tool in enumerate(self.tool_sequence, 1):
            lines.append(f"{i}. `{tool}`")
        lines.extend(["", "## Usage", "", "```python", "from gleanchwah.skills.manager import SkillManager"])
        lines.append(f"SkillManager().use_skill('{self.name}', args={{...}})")
        lines.extend(["```", "", "## Generated", "", f"`{self.created_at}`", ""])
        return "\n".join(lines)


@dataclass
class SkillDraft:
    """Skill草稿（含生成的所有文件）."""

    name: str
    skill_md: str
    skill_py: str
    test_py: str
    plugin_json: str
    metadata: dict[str, Any] = field(default_factory=dict)


class SkillAutoExtractor:
    """从历史trace自动提取Skill."""

    def __init__(self, crystallized_dir: str = "gleanchwah/skills/crystallized") -> None:
        self._crystallized_dir = Path(crystallized_dir)
        self._templates: dict[str, SkillTemplate] = {}
        self._trace_buffer: list[dict[str, Any]] = []
        self._min_frequency = 2  # 至少出现2次才提取
        self._min_success_rate = 0.7  # 最低成功率

    def add_trace(self, trace: dict[str, Any]) -> None:
        """添加一条执行trace供分析."""
        self._trace_buffer.append(trace)

    def extract(self) -> list[SkillTemplate]:
        """从trace buffer中提取可复用的Skill模板."""
        if not self._trace_buffer:
            return []

        # 1. 按 tool 序列分组
        sequences: dict[tuple[str, ...], list[dict[str, Any]]] = {}
        for trace in self._trace_buffer:
            tools = tuple(tc.get("name", "") for tc in trace.get("tool_calls", []))
            if len(tools) >= 2:
                sequences.setdefault(tools, []).append(trace)

        # 2. 提取高频序列
        templates = []
        for tools, traces in sequences.items():
            if len(traces) < self._min_frequency:
                continue
            successes = sum(1 for t in traces if t.get("success", True))
            rate = successes / len(traces)
            if rate < self._min_success_rate:
                continue
            template = self._build_template(tools, traces)
            self._templates[template.name] = template
            templates.append(template)

        self._trace_buffer.clear()
        logger.info("Auto-extracted %d skill templates from %d traces", len(templates), len(sequences))
        return templates

    def _build_template(self, tools: tuple[str, ...], traces: list[dict[str, Any]]) -> SkillTemplate:
        """构建Skill模板."""

        durations = [t.get("duration_ms", 0) for t in traces]
        successes = sum(1 for t in traces if t.get("success", True))

        # 推断名称：使用最频繁的工具组合
        name_seed = "_".join(tools[:3])
        name = f"auto_{re.sub(r'[^a-z0-9_]', '', name_seed.lower())}_{len(traces)}x"

        # 收集输入输出模式
        inputs: Counter = Counter()
        outputs: Counter = Counter()
        for t in traces:
            for k in t.get("inputs", {}):
                inputs[k] += 1
            for k in t.get("outputs", {}):
                outputs[k] += 1

        return SkillTemplate(
            name=name,
            description=f"Auto-extracted: {' → '.join(tools)}",
            tool_sequence=list(tools),
            input_pattern=dict(inputs.most_common(5)),
            output_pattern=dict(outputs.most_common(5)),
            frequency=len(traces),
            avg_duration_ms=sum(durations) / max(len(durations), 1),
            success_rate=successes / len(traces),
            source_traces=[t.get("trace_id", "") for t in traces[:5]],
            created_at=datetime.now().isoformat(),
        )

    def generate_draft(self, template: SkillTemplate) -> SkillDraft:
        """从模板生成完整Skill草稿."""
        # 生成 skill.py
        skill_py = self._generate_skill_py(template)
        test_py = self._generate_test_py(template)
        plugin_json = self._generate_plugin_json(template)

        return SkillDraft(
            name=template.name,
            skill_md=template.to_markdown(),
            skill_py=skill_py,
            test_py=test_py,
            plugin_json=plugin_json,
            metadata={
                "tool_sequence": template.tool_sequence,
                "frequency": template.frequency,
                "avg_duration_ms": template.avg_duration_ms,
                "success_rate": template.success_rate,
            },
        )

    def _generate_skill_py(self, template: SkillTemplate) -> str:
        """生成skill.py代码模板."""
        tools_calls = "\n".join(
            f'    result = await context.invoke_tool("{tool}", args)' for tool in template.tool_sequence
        )
        return f'''"""Auto-extracted skill: {template.name}."""

from __future__ import annotations

skill_meta = {{
    "name": "{template.name}",
    "description": "{template.description}",
    "category": "auto_extracted",
    "version": "0.1.0",
}}


async def execute(args: dict, context: dict) -> str:
    """Execute the auto-extracted skill."""
{tools_calls}
    return result
'''

    def _generate_test_py(self, template: SkillTemplate) -> str:
        """生成测试模板."""
        return f'''"""Tests for auto-extracted skill {template.name}."""

import pytest
from gleanchwah.skills.builtin.{template.name} import execute


@pytest.mark.asyncio
async def test_skeleton():
    """占位测试 — 待补充业务逻辑."""
    result = await execute({{}}, {{}})
    assert isinstance(result, str)
'''

    def _generate_plugin_json(self, template: SkillTemplate) -> str:
        """生成plugin.json清单."""
        return json.dumps(
            {
                "name": template.name,
                "version": "0.1.0",
                "description": template.description,
                "entry": "skill.py",
                "category": "auto_extracted",
                "auto_extracted": True,
                "frequency": template.frequency,
            },
            indent=2,
        )

    def save_skill(self, draft: SkillDraft) -> Path:
        """保存Skill到crystallized目录."""
        skill_dir = self._crystallized_dir / draft.name
        skill_dir.mkdir(parents=True, exist_ok=True)
        (skill_dir / "SKILL.md").write_text(draft.skill_md, encoding="utf-8")
        (skill_dir / "skill.py").write_text(draft.skill_py, encoding="utf-8")
        (skill_dir / "plugin.json").write_text(draft.plugin_json, encoding="utf-8")
        tests_dir = skill_dir / "tests"
        tests_dir.mkdir(exist_ok=True)
        (tests_dir / "test_skill.py").write_text(draft.test_py, encoding="utf-8")
        logger.info("Saved auto-extracted skill to %s", skill_dir)
        return skill_dir

    def get_fingerprint(self, tools: list[str]) -> str:
        """生成工具序列指纹."""
        return hashlib.sha256("|".join(tools).encode()).hexdigest()[:12]


# ── Skill Meta ────────────────────────────────────────────────────────────


skill_meta = {
    "name": "skill_auto_extractor",
    "description": "任务完成后自动分析trace，提取高频工具序列并沉淀为可复用的Skill模板。对标WorkBuddy技能自动沉淀能力。",
    "category": "meta",
    "version": "0.1.0",
}


async def execute(args: dict, context: dict) -> str:
    """Run skill auto-extraction on buffered traces.

    Args:
        args: {traces: list of trace dicts, min_frequency: int, save: bool}
        context: Skill execution context.
    """
    extractor = SkillAutoExtractor()
    for trace in args.get("traces", []):
        extractor.add_trace(trace)
    if "min_frequency" in args:
        extractor._min_frequency = args["min_frequency"]
    templates = extractor.extract()
    drafts = [extractor.generate_draft(t) for t in templates]
    if args.get("save", False):
        for d in drafts:
            extractor.save_skill(d)
    return json.dumps(
        {
            "extracted_count": len(templates),
            "templates": [
                {
                    "name": t.name,
                    "frequency": t.frequency,
                    "success_rate": round(t.success_rate, 2),
                    "tool_sequence": t.tool_sequence,
                }
                for t in templates
            ],
            "saved_count": len(drafts) if args.get("save", False) else 0,
        },
        indent=2,
        ensure_ascii=False,
    )