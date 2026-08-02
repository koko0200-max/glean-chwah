"""Tests for the Chart Engine abstraction layer.

Covers:
    - Semantic type registry (inference, registration, Chinese aliases)
    - Auto layout engine (scale inference, rotation, padding)
    - Chart compiler (backend selection, fallback, end-to-end)
    - ChartSpec.to_flint_input() conversion
"""

from __future__ import annotations

import pytest

# matplotlib is an OPTIONAL backend (see pyproject [chart] extra). Skip the
# matplotlib-bound tests gracefully when it is not installed instead of
# failing the whole suite.
pytest.importorskip("matplotlib")

from gleanchwah.engine.chart import (
    AutoLayoutEngine,
    ChartCompiler,
    ChartSpec,
    SemanticTypeRegistry,
    compile_chart,
    reset_compiler,
)

# ═══════════════════════════════════════════════════════════════════════════
# Semantic Type Registry
# ═══════════════════════════════════════════════════════════════════════════


class TestSemanticTypeRegistry:
    def test_get_hint_known_type(self):
        hint = SemanticTypeRegistry.get_hint("Price")
        assert hint.scale == "linear"
        assert hint.category == "quantitative"
        assert "$" in hint.format

    def test_get_hint_unknown_type_returns_default(self):
        hint = SemanticTypeRegistry.get_hint("Nonexistent")
        assert hint.scale == "linear"  # default
        assert hint.category == "nominal"

    def test_infer_from_field_name_english(self):
        assert SemanticTypeRegistry.infer_from_field_name("price") == "Price"
        assert SemanticTypeRegistry.infer_from_field_name("revenue") == "Revenue"
        assert SemanticTypeRegistry.infer_from_field_name("city") == "City"
        assert SemanticTypeRegistry.infer_from_field_name("date") == "Date"

    def test_infer_from_field_name_chinese(self):
        assert SemanticTypeRegistry.infer_from_field_name("价格") == "Price"
        assert SemanticTypeRegistry.infer_from_field_name("城市") == "City"
        assert SemanticTypeRegistry.infer_from_field_name("缺货率") == "Percentage"
        assert SemanticTypeRegistry.infer_from_field_name("运费") == "Price"

    def test_infer_from_field_name_substring(self):
        assert SemanticTypeRegistry.infer_from_field_name("unit_price") == "Price"
        assert SemanticTypeRegistry.infer_from_field_name("order_date") == "Date"

    def test_infer_from_field_name_empty(self):
        assert SemanticTypeRegistry.infer_from_field_name("") == "Category"

    def test_infer_for_data(self):
        data = [
            {"city": "Beijing", "sales": 1200, "date": "2025-01-01"},
        ]
        types = SemanticTypeRegistry.infer_for_data(data)
        assert types["city"] == "City"
        assert types["sales"] == "Quantity"
        assert types["date"] == "Date"

    def test_infer_for_data_empty(self):
        assert SemanticTypeRegistry.infer_for_data([]) == {}

    def test_register_custom_type(self):
        SemanticTypeRegistry.register("CustomMetric", SemanticTypeRegistry.get_hint("Quantity"))
        assert "CustomMetric" in SemanticTypeRegistry.all_type_names()

    def test_inference_cache_works(self):
        """Repeated calls should return cached results."""
        result1 = SemanticTypeRegistry.infer_from_field_name("test_cached_field_xyz")
        result2 = SemanticTypeRegistry.infer_from_field_name("test_cached_field_xyz")
        assert result1 == result2 == "Category"
        # Verify it's in the cache
        assert "test_cached_field_xyz" in SemanticTypeRegistry._inference_cache

    def test_register_invalidates_cache(self):
        """Registering a new type should clear the inference cache."""
        SemanticTypeRegistry.infer_from_field_name("cache_test_field")
        assert len(SemanticTypeRegistry._inference_cache) > 0
        SemanticTypeRegistry.register("NewType", SemanticTypeRegistry.get_hint("Quantity"))
        assert len(SemanticTypeRegistry._inference_cache) == 0

    def test_substring_match_prefers_longer_keys(self):
        """Longer substring matches should take priority over shorter ones."""
        # 'order_date' should match 'date' → Date, not some shorter key
        assert SemanticTypeRegistry.infer_from_field_name("order_date") == "Date"
        # 'unit_price' should match 'price' → Price
        assert SemanticTypeRegistry.infer_from_field_name("unit_price") == "Price"

    def test_register_field_hint(self):
        SemanticTypeRegistry.register_field_hint("my_special_field", "Price")
        assert SemanticTypeRegistry.infer_from_field_name("my_special_field") == "Price"

    def test_all_type_names_contains_core_types(self):
        names = SemanticTypeRegistry.all_type_names()
        for expected in ["Quantity", "Price", "Category", "Date", "Country", "Percentage"]:
            assert expected in names


# ═══════════════════════════════════════════════════════════════════════════
# Auto Layout Engine
# ═══════════════════════════════════════════════════════════════════════════


class TestAutoLayoutEngine:
    def setup_method(self):
        self.engine = AutoLayoutEngine()

    def test_basic_layout(self):
        data = [{"city": "A", "sales": 100}, {"city": "B", "sales": 200}]
        layout = self.engine.compute(
            data=data,
            x_field="city",
            y_field="sales",
            color_field="",
            chart_type="bar",
            semantic_types={},
        )
        assert layout.cardinality == 2
        assert layout.x_label_rotate == 0  # ≤6 items
        assert "city" in layout.scales
        assert "sales" in layout.scales

    def test_rotation_for_many_items(self):
        data = [{"m": f"item{i}", "v": i} for i in range(15)]
        layout = self.engine.compute(
            data=data,
            x_field="m",
            y_field="v",
            color_field="",
            chart_type="bar",
            semantic_types={},
        )
        assert layout.x_label_rotate == 90  # >12 items

    def test_legend_shown_when_color_field(self):
        data = [{"city": "A", "sales": 100, "region": "East"}]
        layout = self.engine.compute(
            data=data,
            x_field="city",
            y_field="sales",
            color_field="region",
            chart_type="bar",
            semantic_types={},
        )
        assert layout.show_legend is True

    def test_legend_hidden_without_color_field(self):
        data = [{"city": "A", "sales": 100}]
        layout = self.engine.compute(
            data=data,
            x_field="city",
            y_field="sales",
            color_field="",
            chart_type="bar",
            semantic_types={},
        )
        assert layout.show_legend is False

    def test_temporal_scale_inferred(self):
        data = [{"date": "2025-01-01", "value": 10}]
        layout = self.engine.compute(
            data=data,
            x_field="date",
            y_field="value",
            color_field="",
            chart_type="line",
            semantic_types={"date": "Date", "value": "Quantity"},
        )
        assert layout.scales["date"]["type"] == "time"
        assert layout.scales["value"]["type"] == "linear"

    def test_padding_adjusts_for_many_items(self):
        data = [{"m": f"item{i}", "v": i} for i in range(20)]
        layout = self.engine.compute(
            data=data,
            x_field="m",
            y_field="v",
            color_field="",
            chart_type="bar",
            semantic_types={},
        )
        assert layout.grid_padding["bottom"] >= 65  # rotated labels


# ═══════════════════════════════════════════════════════════════════════════
# ChartSpec
# ═══════════════════════════════════════════════════════════════════════════


class TestChartSpec:
    def test_to_flint_input_basic(self):
        spec = ChartSpec(
            data=[{"category": "A", "value": 30}],
            chart_type="bar",
            x_field="category",
            y_field="value",
        )
        flint_input = spec.to_flint_input()
        assert flint_input["data"]["values"] == spec.data
        assert flint_input["chart_spec"]["chartType"] == "bar"
        assert flint_input["chart_spec"]["encodings"]["x"]["field"] == "category"
        assert flint_input["chart_spec"]["encodings"]["y"]["field"] == "value"
        assert flint_input["chart_spec"]["baseSize"]["width"] == 600

    def test_to_flint_input_with_title_and_color(self):
        spec = ChartSpec(
            data=[{"city": "BJ", "sales": 100, "region": "North"}],
            chart_type="bar",
            x_field="city",
            y_field="sales",
            color_field="region",
            title="Sales by City",
        )
        flint_input = spec.to_flint_input()
        assert flint_input["chart_spec"]["title"] == "Sales by City"
        assert flint_input["chart_spec"]["encodings"]["color"]["field"] == "region"

    def test_to_flint_input_with_semantic_types(self):
        spec = ChartSpec(
            data=[{"city": "BJ", "price": 100}],
            chart_type="bar",
            x_field="city",
            y_field="price",
            semantic_types={"city": "City", "price": "Price"},
        )
        flint_input = spec.to_flint_input()
        assert flint_input["semantic_types"]["city"] == "City"
        assert flint_input["semantic_types"]["price"] == "Price"


# ═══════════════════════════════════════════════════════════════════════════
# Chart Compiler (end-to-end with matplotlib fallback)
# ═══════════════════════════════════════════════════════════════════════════


class TestChartCompiler:
    def test_compile_bar_chart_matplotlib(self):
        """The compiler should produce an <img> tag via matplotlib."""
        spec = ChartSpec(
            data=[{"city": "Beijing", "sales": 1200}, {"city": "Shanghai", "sales": 1500}],
            chart_type="bar",
            x_field="city",
            y_field="sales",
            title="Sales by City",
            backend="matplotlib",  # Force matplotlib
        )
        result = compile_chart(spec)
        assert result.html
        assert "data:image/png;base64" in result.html
        assert result.backend == "matplotlib"

    def test_compile_line_chart(self):
        spec = ChartSpec(
            data=[{"month": "Jan", "revenue": 5000}, {"month": "Feb", "revenue": 6000}],
            chart_type="line",
            x_field="month",
            y_field="revenue",
            backend="matplotlib",
        )
        result = compile_chart(spec)
        assert "data:image/png;base64" in result.html

    def test_compile_pie_chart(self):
        spec = ChartSpec(
            data=[{"category": "A", "count": 30}, {"category": "B", "count": 70}],
            chart_type="pie",
            x_field="category",
            y_field="count",
            backend="matplotlib",
        )
        result = compile_chart(spec)
        assert result.html

    def test_compile_auto_backend_selects_available(self):
        """Auto backend should pick whatever is available."""
        spec = ChartSpec(
            data=[{"x": "A", "y": 1}],
            chart_type="bar",
            x_field="x",
            y_field="y",
            backend="auto",
        )
        result = compile_chart(spec)
        assert result.backend in ("matplotlib", "flint", "echarts")
        assert result.html

    def test_compile_empty_data(self):
        spec = ChartSpec(data=[], chart_type="bar")
        result = compile_chart(spec)
        assert "No data" in result.html or "error" in result.html.lower()

    def test_compile_with_auto_semantic_inference(self):
        """When semantic_types is empty, the compiler should infer them."""
        spec = ChartSpec(
            data=[{"city": "BJ", "price": 100, "date": "2025-01-01"}],
            chart_type="bar",
            x_field="city",
            y_field="price",
            backend="matplotlib",
        )
        compiler = ChartCompiler()
        result = compiler.compile(spec)
        assert result.html
        # Semantic types should have been inferred
        assert spec.semantic_types  # Should be populated after compile

    def test_compiler_available_backends(self):
        compiler = ChartCompiler()
        backends = compiler.available_backends
        assert "matplotlib" in backends  # Always available

    def test_compile_includes_timing_metadata(self):
        """Compiled results should include compile_time_ms in metadata."""
        spec = ChartSpec(
            data=[{"x": "A", "y": 1}, {"x": "B", "y": 2}],
            chart_type="bar",
            x_field="x",
            y_field="y",
            backend="matplotlib",
        )
        result = compile_chart(spec)
        assert "compile_time_ms" in result.metadata
        assert result.metadata["compile_time_ms"] >= 0

    def test_reset_compiler_clears_singleton(self):
        """reset_compiler() should clear the default singleton."""
        import gleanchwah.engine.chart.compiler as cmp_mod

        # Ensure singleton exists
        spec = ChartSpec(
            data=[{"x": "A", "y": 1}],
            chart_type="bar",
            x_field="x",
            y_field="y",
            backend="matplotlib",
        )
        compile_chart(spec)
        assert cmp_mod._default_compiler is not None
        # Reset
        reset_compiler()
        assert cmp_mod._default_compiler is None

    def test_compiler_with_custom_flint_timeout(self):
        """ChartCompiler should accept a custom flint_timeout parameter."""
        compiler = ChartCompiler(flint_timeout=30)
        flint_backend = compiler._backends["flint"]
        assert flint_backend._timeout == 30

    def test_layout_engine_caches_hints(self):
        """AutoLayoutEngine should cache hint resolutions."""
        engine = AutoLayoutEngine()
        data = [{"city": "A", "sales": 100}]
        engine.compute(
            data=data,
            x_field="city",
            y_field="sales",
            color_field="",
            chart_type="bar",
            semantic_types={},
        )
        # Cache should have entries for the fields
        assert len(engine._hint_cache) > 0

    def test_matplotlib_backend_custom_colors(self):
        """MatplotlibBackend should accept a custom color palette."""
        from gleanchwah.engine.chart.backends import MatplotlibBackend

        custom_colors = ["#ff0000", "#00ff00", "#0000ff"]
        backend = MatplotlibBackend(colors=custom_colors)
        assert backend._colors == custom_colors

    def test_flint_backend_reset_probe(self):
        """FlintBackend.reset_probe() should clear cached availability."""
        from gleanchwah.engine.chart.backends.flint import FlintBackend

        backend = FlintBackend()
        # Force probe
        _ = backend.available
        assert backend._available is not None
        # Reset
        backend.reset_probe()
        assert backend._available is None

    def test_compile_chinese_field_names(self):
        """Chinese field names should work with semantic type inference."""
        spec = ChartSpec(
            data=[
                {"城市": "北京", "销售额": 1200},
                {"城市": "上海", "销售额": 1500},
            ],
            chart_type="柱状图",
            x_field="城市",
            y_field="销售额",
            backend="matplotlib",
        )
        result = compile_chart(spec)
        assert result.html
        assert "data:image/png;base64" in result.html


# ═══════════════════════════════════════════════════════════════════════════
# flint_chart skill (end-to-end)
# ═══════════════════════════════════════════════════════════════════════════


class TestFlintChartSkill:
    @pytest.mark.asyncio
    async def test_skill_execute_bar(self):
        from gleanchwah.skills.builtin.flint_chart import execute

        result = await execute(
            {
                "data": [{"city": "Beijing", "sales": 1200}, {"city": "Shanghai", "sales": 1500}],
                "chart_type": "bar",
                "x_field": "city",
                "y_field": "sales",
                "title": "Sales",
                "backend": "matplotlib",
            },
            {},
        )
        assert "data:image/png;base64" in result or "data-echarts" in result

    @pytest.mark.asyncio
    async def test_skill_execute_chinese(self):
        from gleanchwah.skills.builtin.flint_chart import execute

        result = await execute(
            {
                "data": [{"月份": "1月", "收入": 5000}, {"月份": "2月", "收入": 6000}],
                "chart_type": "折线图",
                "x_field": "月份",
                "y_field": "收入",
                "backend": "matplotlib",
            },
            {},
        )
        assert "data:image/png;base64" in result or "data-echarts" in result

    @pytest.mark.asyncio
    async def test_skill_execute_empty_data(self):
        from gleanchwah.skills.builtin.flint_chart import execute

        result = await execute({"data": [], "chart_type": "bar"}, {})
        assert "Error" in result

    @pytest.mark.asyncio
    async def test_skill_execute_values_format(self):
        from gleanchwah.skills.builtin.flint_chart import execute

        result = await execute(
            {
                "data": {"values": [{"x": "A", "y": 10}]},
                "chart_type": "bar",
                "backend": "matplotlib",
            },
            {},
        )
        assert "data:image/png;base64" in result or "data-echarts" in result

    @pytest.mark.asyncio
    async def test_skill_returns_backend_comment(self):
        from gleanchwah.skills.builtin.flint_chart import execute

        result = await execute(
            {
                "data": [{"x": "A", "y": 10}],
                "chart_type": "bar",
                "backend": "matplotlib",
            },
            {},
        )
        assert "chart backend:" in result
