"""jieba 中文分词 + FTS5 集成测试（P2 #7）。

验证：
1. jieba 正确安装并加载（依赖 requirements.txt 已声明 jieba）
2. FTS5 中文搜索能命中 (vs unicode61 fallback)
3. 实际数据流：UnifiedMemory.ingest → search 端到端
"""

import sqlite3
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from gleanchwah.data.fts_tokenizer import (
    _cjkchar_tokenize,
    jieba_available,
    reset,
    tokenize,
)

# ── skipif 守卫：jieba 未安装时跳过依赖 jieba 的测试 ───────────────────
# 不依赖 jieba 的测试（fallback 行为、空串、标点等）不加守卫，照常运行。
need_jieba = pytest.mark.skipif(
    not jieba_available(),
    reason="jieba not installed — install with: pip install jieba",
)


# ── Test 1: jieba 加载状态 ────────────────────────────────────────────


@need_jieba
class TestJiebaAvailable:
    """验证 jieba 已被安装（requirements.txt 在 dev extras 包含）。"""

    def test_jieba_is_available(self):
        """jieba 应该可用（已通过 pip 安装到 venv）。"""
        assert jieba_available() is True, "jieba not installed! Run: pip install jieba"

    def test_tokenize_uses_jieba_when_available(self):
        """jieba 可用时 tokenize 应输出分词而非字符级。"""
        text = "广东基地缺货率"
        out = tokenize(text)
        # jieba 输出词组（"广 东 基 地 缺 货 率" vs "广东 基地 缺 货 率"）
        # 不应等于 cjkchar 输出
        cjk_out = _cjkchar_tokenize(text)
        assert out != cjk_out

    def test_tokenize_handles_long_text(self):
        """长文本分词性能可接受。"""
        text = "广东基地缺货率分析需要拉取最近三个月的数据进行趋势对比预测" * 3
        out = tokenize(text)
        assert len(out) > 0
        assert len(out.split()) > 10  # 多于 10 个有效 tokens


# ── Test 2: tokenize 正确性 ───────────────────────────────────────────


class TestJiebaTokenizeCorrectness:
    """jieba 分词的语义正确性。"""

    @need_jieba
    def test_proper_word_segmentation(self):
        text = "广东基地缺货率分析"
        out = tokenize(text)
        tokens = out.split()
        # 预期应包含语义词：广东、基地、缺货、率
        # 不一定每次都准确，但至少比 cjkchar 更紧凑
        cjk_tokens = _cjkchar_tokenize(text).split()
        # jieba 应输出更少 tokens（合并为词组）
        assert len(tokens) <= len(cjk_tokens)

    def test_english_preserved(self):
        """英文不应该被 jieba 拆分。"""
        text = "Python Programming 中文支持"
        out = tokenize(text)
        # English words preserved
        assert "Python" in out or "python" in out.lower()
        assert "Programming" in out or "programming" in out.lower()

    def test_empty_string(self):
        assert tokenize("") == ""

    def test_whitespace_only(self):
        assert tokenize("   \n\t  ") == ""

    def test_punctuation_preserved(self):
        """标点和数字应保留。"""
        text = "数据: 1234.56 元"
        out = tokenize(text)
        assert "1234.56" in out or "1234" in out

    def test_reset_works(self):
        """reset() 函数应清空缓存（用于测试或多场景切换）。"""
        reset()
        # 重新加载应该仍然正常
        out = tokenize("测试文本")
        assert len(out) > 0


# ── Test 3: FTS5 集成 (SQLite) ────────────────────────────────────────


class TestFTS5Integration:
    """FTS5 + jieba 搜索精度对比（端到端搜索）。"""

    @pytest.fixture
    def fts_db(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name
        conn = sqlite3.connect(db_path)
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS docs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL,
                tag TEXT DEFAULT ''
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS docs_fts USING fts5(
                content, tokenize='unicode61'
            );
            CREATE TRIGGER IF NOT EXISTS docs_ai AFTER INSERT ON docs BEGIN
                INSERT INTO docs_fts(rowid, content) VALUES (new.id, new.content);
            END;
        """)
        conn.commit()
        yield conn, db_path
        conn.close()
        Path(db_path).unlink(missing_ok=True)

    @need_jieba
    def test_jieba_indexed_search(self, fts_db):
        """用 jieba 分词后插入，FTS5 should match."""
        conn, _ = fts_db
        # 预分词后插入（模拟 UnifiedMemory 的 ingest 流程）
        docs = [
            "广东 基地 缺货率 上升",
            "江苏 成本 控制 良好",
            "北京 市场 报告",
        ]
        for d in docs:
            tokenized = tokenize(d)
            conn.execute(
                "INSERT INTO docs (content) VALUES (?)",
                (tokenized,),
            )
        conn.commit()

        # Search with single tokens (jieba splits "缺货率" → "缺货 率")
        query_terms = ["缺货", "成本", "市场"]
        for q in query_terms:
            rows = conn.execute(
                "SELECT content FROM docs_fts WHERE docs_fts MATCH ?",
                (q,),
            ).fetchall()
            assert len(rows) >= 1, f"Query '{q}' should hit at least one doc"

    def test_unindexed_chinese(self, fts_db):
        """未分词的纯中文（unicode61 fallback）通常不命中。"""
        conn, _ = fts_db
        # 不分词直接插入
        conn.execute(
            "INSERT INTO docs (content) VALUES (?)",
            ("广东基地缺货率上升",),
        )
        conn.commit()

        # 全中文查询通常命中不了 (unicode61 不切分汉字)
        rows = conn.execute(
            "SELECT content FROM docs_fts WHERE docs_fts MATCH ?",
            ("缺货率",),
        ).fetchall()
        # unicode61 不分词 → 0 命中是正常的
        assert len(rows) == 0

    @need_jieba
    def test_jieba_recovers_missing_terms(self, fts_db):
        """jieba 分词后能命中原本 unicode61 丢掉的查询。"""
        conn, _ = fts_db
        # 分词后存
        docs = [
            tokenize("物流成本上升"),
            tokenize("数据分析需求"),
            tokenize("区域市场报告"),
        ]
        for d in docs:
            conn.execute("INSERT INTO docs (content) VALUES (?)", (d,))
        conn.commit()

        # 测试单词查询
        for query in ["物流", "成本", "数据", "市场"]:
            rows = conn.execute(
                "SELECT content FROM docs_fts WHERE docs_fts MATCH ?",
                (query,),
            ).fetchall()
            assert len(rows) >= 1, f"'{query}' should match after jieba"


# ── Test 4: UnifiedMemory 端到端（P2 #7 主目标）─────────────────────


class TestUnifiedMemoryJiebaIntegration:
    """P2 #7 — 验证 UnifiedMemory 启用 jieba 后中文搜索大幅改善。"""

    @pytest.fixture
    def memory(self, tmp_path):
        from gleanchwah.core.memory import UnifiedMemory

        mem = UnifiedMemory(memory_dir=tmp_path / "mem")
        yield mem
        mem.close()

    @need_jieba
    def test_ingest_chinese_with_jieba(self, memory):
        """中文记忆写入 + jieba 分词 + FTS5 索引。"""
        # 写入 5 条中文记忆
        memory.ingest("广东基地8月缺货率达到32.5%", source="daily", layer="L0")
        memory.ingest("福建基地生产成本上升5%", source="daily", layer="L0")
        memory.ingest("物流成本区域差异分析", source="daily", layer="L0")
        memory.ingest("江苏浙江订单汇总完毕", source="daily", layer="L0")
        memory.ingest("Python 编程技能测试", source="daily", layer="L0")
        memory.close()

        # 用新 memory 实例读
        from gleanchwah.core.memory import UnifiedMemory

        m2 = UnifiedMemory(memory_dir=memory._memory_dir)
        try:
            # 搜索"缺货率" - jieba 启用后应能命中
            results = m2.search("缺货率", top_k=5)
            assert len(results) >= 1, "Should find the shortage rate doc"

            # 搜索"成本"
            results = m2.search("成本", top_k=5)
            assert len(results) >= 2, "Should find multiple cost docs"

            # 搜索"Python"
            results = m2.search("Python", top_k=5)
            assert len(results) >= 1, "Should find Python doc"
        finally:
            m2.close()

    def test_unicode61_fallback_works_when_jieba_disabled(self, tmp_path):
        """当 jieba 不可用时，cjkchar 兜底仍能让 unicode61 命中（拆分字符）。"""
        from gleanchwah.core.memory import UnifiedMemory

        # Force jieba off
        with patch("gleanchwah.data.fts_tokenizer._load_jieba", return_value=None):  # noqa: SIM117
            with patch("gleanchwah.data.fts_tokenizer._available", False):
                # 写入 → fallback to cjkchar
                mem = UnifiedMemory(memory_dir=tmp_path / "mem_fallback")
                mem.ingest("广东基地缺货率", source="daily", layer="L0")
                mem.close()

                mem2 = UnifiedMemory(memory_dir=tmp_path / "mem_fallback")
                try:
                    # 单字应该能命中（cjkchar 拆分每个汉字）
                    results = mem2.search("广", top_k=5)
                    assert len(results) >= 1
                finally:
                    mem2.close()


# ── Test 5: 性能 ──────────────────────────────────────────────────────


@need_jieba
class TestJiebaPerformance:
    """jieba 性能基线。"""

    def test_typical_chinese_text_under_100ms(self):
        """典型中文文本分词 < 100ms。"""
        import time

        text = "广东基地缺货率分析需要拉取最近三个月的数据进行趋势对比预测" * 5
        t0 = time.perf_counter()
        for _ in range(10):
            tokenize(text)
        elapsed = (time.perf_counter() - t0) * 1000 / 10
        assert elapsed < 100, f"Too slow: {elapsed:.1f}ms/iter"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
