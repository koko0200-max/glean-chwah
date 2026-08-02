"""skill_auto_extractor — 自动沉淀Skill测试.

对标WorkBuddy技能自动沉淀能力。
覆盖SkillTemplate/SkillDraft/SkillAutoExtractor的完整生命周期。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from gleanchwah.skills.builtin.skill_auto_extractor import (
    SkillAutoExtractor,
    SkillDraft,
    SkillTemplate,
    execute,
    skill_meta,
)

# ── skill_meta & execute 接口契约 ────────────────────────────────────────────


class TestSkillInterface:
    """Skill接口契约：skill_meta + execute 函数."""

    def test_skill_meta_has_required_fields(self):
        meta = skill_meta
        assert meta["name"] == "skill_auto_extractor"
        assert "description" in meta
        assert meta["category"] == "meta"
        assert meta["version"] == "0.1.0"

    def test_execute_is_async_callable(self):
        assert callable(execute)
        import inspect
        assert inspect.iscoroutinefunction(execute)


# ── SkillTemplate 数据类 ─────────────────────────────────────────────────────


class TestSkillTemplate:
    """Skill模板数据类."""

    def test_template_defaults(self):
        t = SkillTemplate(name="x", description="y")
        assert t.tool_sequence == []
        assert t.input_pattern == {}
        assert t.output_pattern == {}
        assert t.frequency == 1
        assert t.success_rate == 1.0
        assert t.source_traces == []

    def test_to_markdown_includes_metadata(self):
        t = SkillTemplate(
            name="weekly_report",
            description="每周生成报告",
            tool_sequence=["db_query", "markdown_render", "email"],
            frequency=5,
            success_rate=0.92,
            created_at="2026-08-02T10:00:00",
        )
        md = t.to_markdown()
        assert "# weekly_report" in md
        assert "weekly_report" in md
        assert "Auto-extracted" in md
        assert "92%" in md
        assert "5 times" in md
        # 工具序列按编号列出
        assert "1. `db_query`" in md
        assert "2. `markdown_render`" in md
        assert "3. `email`" in md
        assert "## Usage" in md


# ── SkillDraft 数据类 ───────────────────────────────────────────────────────


class TestSkillDraft:
    """Skill草稿数据类（生成的4个文件）."""

    def test_draft_holds_all_artifacts(self):
        d = SkillDraft(
            name="x",
            skill_md="# x",
            skill_py="skill_meta = {}\nasync def execute(a, c): return ''",
            test_py="def test_x(): pass",
            plugin_json='{"name": "x"}',
        )
        assert d.name == "x"
        assert d.skill_md.startswith("#")
        assert "execute" in d.skill_py
        assert "test_x" in d.test_py
        assert json.loads(d.plugin_json)["name"] == "x"


# ── SkillAutoExtractor 核心流程 ──────────────────────────────────────────────


class TestSkillAutoExtractor:
    """自动沉淀器核心流程."""

    def _make_extractor(self, tmp_path: Path) -> SkillAutoExtractor:
        return SkillAutoExtractor(crystallized_dir=str(tmp_path / "crystallized"))

    def _make_trace(self, tools: list[str], success: bool = True) -> dict:
        return {
            "trace_id": f"t-{hash(tuple(tools)) & 0xFFFF:04x}",
            "tool_calls": [{"name": t} for t in tools],
            "inputs": {"query": "data"},
            "outputs": {"summary": "ok"},
            "success": success,
            "duration_ms": 100,
        }

    def test_no_traces_returns_empty(self, tmp_path: Path):
        ext = self._make_extractor(tmp_path)
        assert ext.extract() == []

    def test_short_sequence_ignored(self, tmp_path: Path):
        """<2 个工具的序列不会触发提取."""
        ext = self._make_extractor(tmp_path)
        ext.add_trace(self._make_trace(["single_tool"]))
        assert ext.extract() == []

    def test_low_frequency_ignored(self, tmp_path: Path):
        """频率不足时跳过."""
        ext = self._make_extractor(tmp_path)
        ext._min_frequency = 3
        ext.add_trace(self._make_trace(["a", "b"]))
        ext.add_trace(self._make_trace(["a", "b"]))
        assert ext.extract() == []

    def test_low_success_rate_ignored(self, tmp_path: Path):
        """成功率 < 0.7 的序列被丢弃."""
        ext = self._make_extractor(tmp_path)
        for _ in range(5):
            ext.add_trace(self._make_trace(["a", "b", "c"], success=False))
        assert ext.extract() == []

    def test_extracts_repeated_successful_sequence(self, tmp_path: Path):
        """高频且高成功率的序列被提取."""
        ext = self._make_extractor(tmp_path)
        for _ in range(4):
            ext.add_trace(self._make_trace(["db_query", "chart_gen", "email"]))
        templates = ext.extract()
        assert len(templates) == 1
        t = templates[0]
        assert "db_query" in t.tool_sequence
        assert "chart_gen" in t.tool_sequence
        assert "email" in t.tool_sequence
        assert t.frequency == 4
        assert t.success_rate == 1.0

    def test_buffer_cleared_after_extract(self, tmp_path: Path):
        ext = self._make_extractor(tmp_path)
        for _ in range(3):
            ext.add_trace(self._make_trace(["x", "y"]))
        ext.extract()
        assert ext._trace_buffer == []

    def test_multiple_patterns_extracted(self, tmp_path: Path):
        """不同序列生成不同模板."""
        ext = self._make_extractor(tmp_path)
        for _ in range(3):
            ext.add_trace(self._make_trace(["db", "chart", "email"]))
        for _ in range(3):
            ext.add_trace(self._make_trace(["web", "json", "api"]))
        templates = ext.extract()
        assert len(templates) == 2

    def test_fingerprint_deterministic(self):
        ext = SkillAutoExtractor()
        fp1 = ext.get_fingerprint(["a", "b", "c"])
        fp2 = ext.get_fingerprint(["a", "b", "c"])
        assert fp1 == fp2
        assert len(fp1) == 12

    def test_fingerprint_differs_by_order(self):
        ext = SkillAutoExtractor()
        assert ext.get_fingerprint(["a", "b"]) != ext.get_fingerprint(["b", "a"])


# ── generate_draft / save_skill ──────────────────────────────────────────────


class TestDraftGeneration:
    """生成草稿与持久化."""

    def test_generate_draft_includes_template(self, tmp_path: Path):
        ext = SkillAutoExtractor(crystallized_dir=str(tmp_path))
        template = SkillTemplate(
            name="auto_db_chart_3x",
            description="pipeline",
            tool_sequence=["db", "chart"],
            frequency=3,
            success_rate=1.0,
            created_at="2026-08-02T10:00:00",
        )
        draft = ext.generate_draft(template)
        assert isinstance(draft, SkillDraft)
        assert draft.name == "auto_db_chart_3x"
        # skill.py 必须包含 skill_meta 和 execute
        assert "skill_meta" in draft.skill_py
        assert "await context.invoke_tool" in draft.skill_py
        assert '"db"' in draft.skill_py
        assert '"chart"' in draft.skill_py
        # test.py 必须包含测试占位
        assert "async def test_skeleton" in draft.test_py
        # plugin.json 必须可解析
        parsed = json.loads(draft.plugin_json)
        assert parsed["name"] == "auto_db_chart_3x"
        assert parsed["auto_extracted"] is True

    def test_save_skill_writes_all_files(self, tmp_path: Path):
        ext = SkillAutoExtractor(crystallized_dir=str(tmp_path))
        template = SkillTemplate(
            name="weekly_summary",
            description="weekly",
            tool_sequence=["db_query", "markdown_render"],
            frequency=5,
            success_rate=0.9,
            created_at="2026-08-02T10:00:00",
        )
        draft = ext.generate_draft(template)
        skill_dir = ext.save_skill(draft)
        assert skill_dir.exists()
        assert (skill_dir / "SKILL.md").exists()
        assert (skill_dir / "skill.py").exists()
        assert (skill_dir / "plugin.json").exists()
        assert (skill_dir / "tests" / "test_skill.py").exists()
        # 文件非空
        assert (skill_dir / "SKILL.md").stat().st_size > 0
        assert (skill_dir / "skill.py").stat().st_size > 0


# ── execute() 端到端 ──────────────────────────────────────────────────────────


class TestExecute:
    """Skill execute() 端到端测试."""

    @pytest.mark.asyncio
    async def test_execute_returns_json_with_extracted_count(self):
        traces = []
        for _ in range(3):
            traces.append(
                {
                    "trace_id": "x",
                    "tool_calls": [{"name": "t1"}, {"name": "t2"}],
                    "inputs": {},
                    "outputs": {},
                    "success": True,
                    "duration_ms": 50,
                }
            )
        result = await execute({"traces": traces, "save": False}, {})
        data = json.loads(result)
        assert "extracted_count" in data
        assert "templates" in data
        assert data["extracted_count"] >= 1
        assert data["saved_count"] == 0  # save=False

    @pytest.mark.asyncio
    async def test_execute_with_empty_traces(self):
        result = await execute({"traces": []}, {})
        data = json.loads(result)
        assert data["extracted_count"] == 0
        assert data["templates"] == []

    @pytest.mark.asyncio
    async def test_execute_respects_min_frequency(self):
        """可通过 args 覆盖 min_frequency."""
        traces = [
            {
                "trace_id": "x",
                "tool_calls": [{"name": "a"}, {"name": "b"}],
                "inputs": {},
                "outputs": {},
                "success": True,
            }
        ]
        # min_frequency=5 时，单条 trace 不会被提取
        result = await execute({"traces": traces, "min_frequency": 5}, {})
        data = json.loads(result)
        assert data["extracted_count"] == 0

    @pytest.mark.asyncio
    async def test_execute_save_true_returns_saved_count(self, tmp_path: Path):
        """save=True 时触发 save_skill."""
        traces = [
            {
                "trace_id": "x",
                "tool_calls": [{"name": "alpha"}, {"name": "beta"}, {"name": "gamma"}],
                "inputs": {},
                "outputs": {},
                "success": True,
            }
            for _ in range(3)
        ]
        # 临时修改 crystallized_dir
        from gleanchwah.skills.builtin import skill_auto_extractor as mod

        original = mod.SkillAutoExtractor
        try:
            mod.SkillAutoExtractor = lambda: SkillAutoExtractor(  # noqa: E731
                crystallized_dir=str(tmp_path)
            )
            result = await execute({"traces": traces, "save": True}, {})
        finally:
            mod.SkillAutoExtractor = original
        data = json.loads(result)
        assert data["saved_count"] >= 1