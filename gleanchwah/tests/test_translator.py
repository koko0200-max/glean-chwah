"""translator.py 单元测试 — LLM 实时翻译层。"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from gleanchwah.i18n.translator import Translator, get_translator

# ── Fixtures ───────────────────────────────────────────────────────────


@pytest.fixture
def mock_model_factory():
    """模拟 ModelFactory — chat 返回翻译结果。"""
    mf = MagicMock()
    mf.chat = AsyncMock(return_value="Q3 销售报告")
    return mf


@pytest.fixture
def translator_no_mf():
    """创建无 model_factory 的 Translator。"""
    return Translator()


@pytest.fixture
def translator(mock_model_factory):
    """创建含 mock model_factory 的 Translator。"""
    return Translator(model_factory=mock_model_factory)


@pytest.fixture(autouse=True)
def clear_cache():
    """每次测试前清空翻译缓存。"""
    from gleanchwah.i18n import translator as tr_mod

    tr_mod._CACHE.clear()
    yield
    tr_mod._CACHE.clear()


# ── 初始化 ─────────────────────────────────────────────────────────────


class TestInit:
    """测试 Translator 初始化。"""

    def test_init_with_model_factory(self, mock_model_factory):
        """传入 model_factory 应保存引用。"""
        tr = Translator(model_factory=mock_model_factory)
        assert tr._mf is mock_model_factory

    def test_init_without_model_factory(self):
        """无参初始化 _mf 应为 None。"""
        tr = Translator()
        assert tr._mf is None

    def test_get_translator_factory(self):
        """get_translator 应返回 Translator 实例。"""
        tr = get_translator()
        assert isinstance(tr, Translator)


# ── translate ─────────────────────────────────────────────────────────


class TestTranslate:
    """测试单段文本翻译。"""

    @pytest.mark.asyncio
    async def test_translate_success(self, translator, mock_model_factory):
        """正常翻译返回译文。"""
        result = await translator.translate("Q3 Sales Report", target="zh_CN")
        assert result == "Q3 销售报告"
        mock_model_factory.chat.assert_called_once()

    @pytest.mark.asyncio
    async def test_translate_empty_string(self, translator):
        """空文本返回原文本。"""
        result = await translator.translate("")
        assert result == ""

    @pytest.mark.asyncio
    async def test_translate_whitespace_only(self, translator):
        """纯空白文本返回原文本。"""
        result = await translator.translate("   ")
        assert result == "   "

    @pytest.mark.asyncio
    async def test_translate_no_model_factory(self, translator_no_mf):
        """无 model_factory 时返回原文本（no-op）。"""
        result = await translator_no_mf.translate("Hello World")
        assert result == "Hello World"

    @pytest.mark.asyncio
    async def test_translate_with_source(self, translator):
        """指定源语言。"""
        result = await translator.translate("Bonjour", target="zh_CN", source="fr")
        assert result == "Q3 销售报告"  # mock 返回固定值

    @pytest.mark.asyncio
    async def test_translate_caches_result(self, translator, mock_model_factory):
        """翻译结果应被缓存。"""
        # 第一次翻译
        await translator.translate("Hello", target="zh_CN")
        call_count = mock_model_factory.chat.call_count
        # 第二次翻译同一文本
        await translator.translate("Hello", target="zh_CN")
        # 不应再次调用 chat
        assert mock_model_factory.chat.call_count == call_count

    @pytest.mark.asyncio
    async def test_translate_cache_different_target(self, translator, mock_model_factory):
        """不同目标语言的缓存键不同。"""
        mock_model_factory.chat.side_effect = [
            "你好世界",
            "Hello World",
        ]
        await translator.translate("Hello World", target="zh_CN")
        await translator.translate("你好世界", target="en_US")
        assert mock_model_factory.chat.call_count == 2

    @pytest.mark.asyncio
    async def test_translate_llm_error_fallback(self, translator, mock_model_factory):
        """LLM 调用失败时返回原文本。"""
        mock_model_factory.chat.side_effect = RuntimeError("LLM unavailable")
        result = await translator.translate("Important text")
        assert result == "Important text"

    @pytest.mark.asyncio
    async def test_translate_strips_quotes(self, translator, mock_model_factory):
        """移除 LLM 可能添加的引号。"""
        mock_model_factory.chat.return_value = '"Q3 销售报告"'
        result = await translator.translate("Q3 Sales Report")
        assert result == "Q3 销售报告"

    @pytest.mark.asyncio
    async def test_translate_strips_japanese_quotes(self, translator, mock_model_factory):
        """移除日文引号「」。"""
        mock_model_factory.chat.return_value = "「Q3 销售报告」"
        result = await translator.translate("Q3 Sales Report")
        assert result == "Q3 销售报告"

    @pytest.mark.asyncio
    async def test_translate_result_as_object(self, translator, mock_model_factory):
        """LLM 返回非字符串对象时应转为字符串。"""
        mock_model_factory.chat.return_value = 42
        result = await translator.translate("text")
        assert result == "42"


# ── translate_batch ───────────────────────────────────────────────────


class TestTranslateBatch:
    """测试批量翻译。"""

    @pytest.mark.asyncio
    async def test_translate_batch_success(self, translator, mock_model_factory):
        """批量翻译成功。"""
        mock_model_factory.chat.return_value = "0. 第一项\n1. 第二项\n2. 第三项"
        result = await translator.translate_batch(
            ["item one", "item two", "item three"], target="zh_CN"
        )
        assert len(result) == 3
        assert result[0] == "第一项"

    @pytest.mark.asyncio
    async def test_translate_batch_empty_list(self, translator):
        """空列表返回空列表。"""
        result = await translator.translate_batch([])
        assert result == []

    @pytest.mark.asyncio
    async def test_translate_batch_no_model_factory(self, translator_no_mf):
        """无 model_factory 时返回原文本列表。"""
        texts = ["a", "b", "c"]
        result = await translator_no_mf.translate_batch(texts)
        assert result == texts

    @pytest.mark.asyncio
    async def test_translate_batch_error_fallback(self, translator, mock_model_factory):
        """批量翻译失败时返回原文本列表。"""
        mock_model_factory.chat.side_effect = RuntimeError("fail")
        texts = ["item1", "item2"]
        result = await translator.translate_batch(texts, target="zh_CN")
        assert result == texts

    @pytest.mark.asyncio
    async def test_translate_batch_partial_parse(self, translator, mock_model_factory):
        """部分行解析失败时保留原文。"""
        mock_model_factory.chat.return_value = "0. 翻译成功\ninvalid line\n2. 另一项"
        texts = ["text1", "text2", "text3"]
        result = await translator.translate_batch(texts, target="zh_CN")
        assert result[0] == "翻译成功"
        assert result[1] == "text2"  # 保留原文
        assert result[2] == "另一项"

    @pytest.mark.asyncio
    async def test_translate_batch_out_of_range_index(self, translator, mock_model_factory):
        """越界索引应被忽略。"""
        mock_model_factory.chat.return_value = "99. 不存在的项"
        texts = ["item1"]
        result = await translator.translate_batch(texts, target="zh_CN")
        assert result == texts


# ── translate_for_report ──────────────────────────────────────────────


class TestTranslateReport:
    """测试报告 dict 翻译。"""

    @pytest.mark.asyncio
    async def test_translate_report_en_target_noop(self, translator, mock_model_factory):
        """en_US 目标时不做翻译。"""
        report = {"title": "Report", "data": [{"name": "Sales"}]}
        result = await translator.translate_for_report(report, target="en_US")
        assert result["title"] == "Report"

    @pytest.mark.asyncio
    async def test_translate_report_no_model_factory(self, translator_no_mf):
        """无 model_factory 时返回原 dict。"""
        report = {"title": "Report"}
        result = await translator_no_mf.translate_for_report(report)
        assert result == report

    @pytest.mark.asyncio
    async def test_translate_report_translates_strings(self, translator, mock_model_factory):
        """翻译 report 中的字符串字段。"""
        mock_model_factory.chat.return_value = "0. 报告"
        report = {"title": "Report", "count": 10}
        result = await translator.translate_for_report(report, target="zh_CN")
        assert result["title"] == "报告"
        assert result["count"] == 10  # 非字符串不变

    @pytest.mark.asyncio
    async def test_translate_report_skips_urls(self, translator, mock_model_factory):
        """URL 开头的字符串不翻译。"""
        mock_model_factory.chat.return_value = "0. 已翻译"
        report = {"link": "http://example.com", "desc": "click here"}
        result = await translator.translate_for_report(report, target="zh_CN")
        assert "http://example.com" in result["link"]
        assert result["desc"] == "已翻译"

    @pytest.mark.asyncio
    async def test_translate_report_handles_nested_dict(self, translator, mock_model_factory):
        """嵌套 dict 中的字符串也应被翻译。"""
        mock_model_factory.chat.return_value = "0. 第一\n1. 第二"
        report = {"section": {"title": "First", "desc": "Second"}}
        result = await translator.translate_for_report(report, target="zh_CN")
        assert result["section"]["title"] == "第一"
        assert result["section"]["desc"] == "第二"


# ── 缓存管理 ──────────────────────────────────────────────────────────


class TestCacheManagement:
    """测试翻译缓存管理。"""

    @pytest.mark.asyncio
    async def test_cache_eviction_at_max(self, translator, mock_model_factory, monkeypatch):
        """缓存满时移除最旧条目。"""
        import gleanchwah.i18n.translator as tr_mod

        monkeypatch.setattr(tr_mod, "_MAX_CACHE", 3)

        # 翻译 5 条不同文本
        for i in range(5):
            mock_model_factory.chat.return_value = f"翻译{i}"
            await translator.translate(f"text{i}", target="zh_CN")

        assert len(tr_mod._CACHE) <= 3

    @pytest.mark.asyncio
    async def test_cache_key_includes_source_target(self, translator, mock_model_factory):
        """缓存键包含 source 和 target。"""
        mock_model_factory.chat.side_effect = ["A", "B"]
        await translator.translate("hello", target="zh_CN", source="en")
        await translator.translate("hello", target="zh_CN", source="fr")
        # 不同 source 应产生两次 chat 调用
        assert mock_model_factory.chat.call_count == 2
