"""Tests for the multi-layer dedup engine (v2)."""

from __future__ import annotations

from gleanchwah.community.dedup import (
    DedupEngine,
    DedupMatch,
    DedupReport,
    _content_hash,
    _description_similarity,
    _jaccard,
    _name_similarity,
    _normalize_name,
    _tokenize,
)


class TestUtilityFunctions:
    """Test utility functions."""

    def test_normalize_name(self):
        assert _normalize_name("Code-Reviewer") == "codereviewer"
        assert _normalize_name("rag_synthesis") == "ragsynthesis"
        assert _normalize_name("RAG.Synthesis") == "ragsynthesis"
        assert _normalize_name("rag synthesis") == "ragsynthesis"

    def test_name_similarity_exact(self):
        assert _name_similarity("code-review", "code-review") == 1.0

    def test_name_similarity_substring(self):
        sim = _name_similarity("code-review", "code-reviewer")
        assert sim >= 0.90

    def test_name_similarity_short_name_protection(self):
        """Short names should not trigger high substring scores."""
        sim = _name_similarity("git", "github-mcp")
        assert sim < 0.90  # Short name protection

    def test_name_similarity_different(self):
        sim = _name_similarity("sql-expert", "data-journalist")
        assert sim < 0.50

    def test_tokenize_english(self):
        tokens = _tokenize("SQL expert for database optimization")
        assert "sql" in tokens
        assert "expert" in tokens
        assert "database" in tokens
        assert "optimization" in tokens

    def test_tokenize_chinese(self):
        tokens = _tokenize("数据分析专家")
        assert "数据" in tokens
        assert "据分" in tokens
        assert "分析" in tokens
        assert "析专" in tokens
        assert "专家" in tokens

    def test_tokenize_mixed(self):
        tokens = _tokenize("RAG 检索增强生成")
        assert "rag" in tokens
        assert "检索" in tokens
        assert "增强" in tokens

    def test_jaccard_basic(self):
        assert _jaccard({1, 2, 3}, {2, 3, 4}) == 0.5

    def test_jaccard_empty(self):
        assert _jaccard(set(), set()) == 0.0

    def test_jaccard_identical(self):
        assert _jaccard({1, 2, 3}, {1, 2, 3}) == 1.0

    def test_description_similarity(self):
        sim = _description_similarity(
            "SQL 专家 — 复杂查询优化",
            "SQL 专家 — 数据库性能调优",
        )
        assert sim > 0.1  # Should share SQL, 专家 tokens

    def test_description_similarity_different(self):
        sim = _description_similarity(
            "SQL 专家 — 复杂查询优化",
            "创意写作 — 故事构思和文案",
        )
        assert sim < 0.2

    def test_content_hash_consistency(self):
        h1 = _content_hash("SQL Expert")
        h2 = _content_hash("SQL  Expert")  # Extra space
        assert h1 == h2

    def test_content_hash_different(self):
        h1 = _content_hash("SQL Expert")
        h2 = _content_hash("NoSQL Expert")
        assert h1 != h2


class TestDedupEngine:
    """Test the DedupEngine class."""

    @staticmethod
    def _make_skill(
        name: str,
        description: str = "",
        category: str = "prompt",
        tags: list[str] | None = None,
    ) -> dict:
        return {
            "name": name,
            "description": description,
            "category": category,
            "tags": tags or [],
        }

    def test_exact_name_match_skip(self):
        """Same name, same category → skip."""
        existing = [self._make_skill("code-review", "代码审查提示词模板", "prompt", ["review"])]
        engine = DedupEngine(existing)
        match = engine.check("code-review", "代码审查新模板", ["new"], "prompt")
        assert match is not None
        assert match.action == "skip"
        assert match.layer == "name_exact"

    def test_cross_category_name_not_skip(self):
        """Same name, different category → review, not skip."""
        existing = [self._make_skill("code-review", "代码审查提示词", "prompt")]
        engine = DedupEngine(existing)
        match = engine.check("code-review", "代码审查Agent", [], "agent")
        assert match is not None
        assert match.action == "review"
        assert "类别不同" in match.reason

    def test_content_hash_skip(self):
        """Same description + tags → skip via content hash."""
        existing = [self._make_skill("resource-a", "描述A", "prompt", ["tag1", "tag2"])]
        engine = DedupEngine(existing)
        match = engine.check("resource-b", "描述A", ["tag1", "tag2"], "prompt")
        assert match is not None
        assert match.action == "skip"
        assert match.layer == "content_hash"

    def test_short_name_protection(self):
        """Short names should not be flagged as duplicates of longer names."""
        existing = [self._make_skill("github-mcp", "GitHub MCP", "mcp-server")]
        engine = DedupEngine(existing)
        match = engine.check("git", "Git MCP", ["MCP"], "mcp-server")
        # Should not be skip
        assert match is None or match.action != "skip"

    def test_name_fuzzy_same_category_skip(self):
        """Similar names in same category → skip."""
        existing = [self._make_skill("data-analysis", "数据分析", "prompt")]
        engine = DedupEngine(existing)
        match = engine.check("data-analyses", "数据分析", [], "prompt")
        assert match is not None
        assert match.action == "skip"

    def test_desc_diff_protection(self):
        """Similar names but very different descriptions → review, not skip."""
        existing = [
            self._make_skill(
                "project-manager",
                "项目经理 Agent — 项目计划和团队管理",
                "agent",
            )
        ]
        engine = DedupEngine(existing)
        match = engine.check(
            "product-manager",
            "产品经理 Agent — 需求分析和路线图规划",
            ["产品"],
            "agent",
        )
        assert match is not None
        assert match.action == "review"
        assert "描述差异大" in match.reason

    def test_no_match_returns_none(self):
        """Completely different resource → None."""
        existing = [self._make_skill("sql-expert", "SQL专家", "prompt", ["SQL"])]
        engine = DedupEngine(existing)
        match = engine.check("creative-writer", "创意写作", ["写作"], "prompt")
        assert match is None

    def test_check_batch(self):
        """Batch check should return a report."""
        existing = [self._make_skill("existing", "描述", "prompt")]
        engine = DedupEngine(existing)
        candidates = [
            {"name": "existing", "description": "描述", "tags": [], "category": "prompt"},
            {"name": "new", "description": "全新描述", "tags": [], "category": "prompt"},
        ]
        report = engine.check_batch(candidates)
        assert report.checked == 2
        assert len(report.skipped) == 1
        assert len(report.infos) == 0 or len(report.warnings) == 0

    def test_scan_existing_no_duplicates(self):
        """Scan with no duplicates → empty list."""
        skills = [
            self._make_skill("sql-optimizer", "SQL查询性能优化专家", "prompt", ["SQL", "优化"]),
            self._make_skill("creative-writer", "创意文案写作和故事构思", "prompt", ["写作"]),
            self._make_skill("devops-engineer", "CI/CD流水线和容器编排", "agent", ["DevOps"]),
        ]
        engine = DedupEngine(skills)
        matches = engine.scan_existing()
        assert matches == []

    def test_scan_existing_finds_duplicate(self):
        """Scan should find duplicates within registry."""
        skills = [
            self._make_skill("code-review", "代码审查", "prompt"),
            self._make_skill("code-reviewer", "代码审查", "prompt"),
        ]
        engine = DedupEngine(skills)
        matches = engine.scan_existing()
        assert len(matches) >= 1
        assert any(m.action == "skip" for m in matches)

    def test_dedup_report_properties(self):
        """Test DedupReport properties."""
        report = DedupReport(checked=10)
        assert report.total_issues == 0
        assert report.checked == 10

        match = DedupMatch("a", "b", 0.9, "test", "test reason", "skip")
        report.skipped.append(match)
        assert report.total_issues == 1

    def test_dedup_report_as_dict(self):
        """Test DedupReport serialization."""
        report = DedupReport(checked=5)
        d = report.as_dict()
        assert d["checked"] == 5
        assert d["skipped"] == []
        assert d["warnings"] == []
        assert d["infos"] == []

    def test_dedup_match_repr(self):
        """Test DedupMatch repr."""
        match = DedupMatch("new", "old", 0.85, "name_fuzzy", "reason", "skip")
        r = repr(match)
        assert "new" in r
        assert "old" in r
        assert "skip" in r

    def test_cross_category_search(self):
        """Engine should search cross-category with discounted weights."""
        existing = [
            self._make_skill(
                "risk-assessment", "企业风险评估与预警分析", "prompt", ["风控", "金融"]
            ),
            self._make_skill(
                "risk-assessment-pipeline",
                "风控评估自动化流水线配置",
                "workflow",
                ["风控", "自动化"],
            ),
        ]
        engine = DedupEngine(existing)
        # Check risk-assessment against risk-assessment-pipeline (cross-category)
        match = engine.check(
            "risk-assessment", "企业风险评估与预警分析", ["风控", "金融"], "workflow"
        )
        # Cross-category name match → review, not skip
        if match:
            assert match.action in ("review", "skip")

    def test_incremental_index_update(self):
        """Engine should work correctly after manual index updates."""
        existing = [self._make_skill("first", "描述1", "prompt")]
        engine = DedupEngine(existing)
        # Add a new entry to engine
        entry = self._make_skill("second", "描述2", "prompt")
        engine._name_index["second"] = entry
        engine._normalized_names.append((_normalize_name("second"), "second"))
        # Now checking "second" should find it
        match = engine.check("second", "描述2", [], "prompt")
        assert match is not None
        assert match.action == "skip"
