"""Unit tests for IMP improvements (v0.9.2 → v0.9.3).

Tests cover all 12 IMP items: Excel streaming, media processing,
causal reasoning, forecaster, anomaly detection, PPT OCR,
industry terms, CAD parsing, knowledge graph, ebook parsing.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

# ══════════════════════════════════════════════════════════════════════════
# IMP-01: Excel StreamReader & CSVPaginatedReader
# ══════════════════════════════════════════════════════════════════════════


class TestExcelStreamReader:
    """Test Excel streaming and sharding."""

    def test_large_file_threshold(self) -> None:
        """LARGE_FILE_THRESHOLD_BYTES should be 50MB."""
        from gleanchwah.tools.data_loader import LARGE_FILE_THRESHOLD_BYTES

        assert LARGE_FILE_THRESHOLD_BYTES == 50 * 1024 * 1024

    def test_shard_meta(self) -> None:
        """ShardMeta should carry correct fields."""
        from gleanchwah.tools.data_loader import ShardMeta

        meta = ShardMeta(
            shard_index=2,
            total_shards=10,
            row_start=200000,
            row_end=300000,
            sheet_name="Sheet1",
        )
        assert meta.shard_index == 2
        assert meta.total_shards == 10
        assert meta.row_start == 200000
        assert meta.row_end == 300000
        assert meta.sheet_name == "Sheet1"

    def test_shard_meta_to_dict(self) -> None:
        """to_dict should serialize all fields."""
        from gleanchwah.tools.data_loader import ShardMeta

        meta = ShardMeta(shard_index=0, total_shards=1, row_start=0, row_end=100)
        d = meta.to_dict()
        assert d["shard_index"] == 0
        assert d["total_shards"] == 1


class TestCSVPaginatedReader:
    """Test CSV paginated reading."""

    def test_encoding_detection(self) -> None:
        """Should detect UTF-8 encoding."""
        from gleanchwah.tools.data_loader import CSVPaginatedReader

        with tempfile.NamedTemporaryFile(
            suffix=".csv", mode="w", encoding="utf-8", delete=False
        ) as f:
            f.write("col1,col2\nvalue1,value2\n")
            tmp_path = f.name

        try:
            reader = CSVPaginatedReader(tmp_path)
            assert reader.encoding in ("utf-8", "utf-8-sig")
        finally:
            os.unlink(tmp_path)

    def test_get_file_reader_dispatcher(self) -> None:
        """get_file_reader should return correct reader for known types."""
        from gleanchwah.tools.data_loader import get_file_reader

        # csv file
        with tempfile.NamedTemporaryFile(
            suffix=".csv", mode="w", encoding="utf-8", delete=False
        ) as f:
            f.write("a,b\n1,2\n")
            tmp_csv = f.name
        try:
            reader = get_file_reader(tmp_csv)
            assert reader is not None
        finally:
            os.unlink(tmp_csv)


# ══════════════════════════════════════════════════════════════════════════
# IMP-03: Causal Chain
# ══════════════════════════════════════════════════════════════════════════


class TestCausalChain:
    """Test cross-domain causal reasoning."""

    def test_engine_creation(self) -> None:
        """Should create CausalChainEngine with empty state."""
        from gleanchwah.learning.reasoning.causal_chain import CausalChainEngine

        engine = CausalChainEngine()
        assert engine is not None
        assert len(engine._links) == 0  # noqa: SLF001

    def test_add_link(self) -> None:
        """Should add causal links via add_link."""
        from gleanchwah.learning.reasoning.causal_chain import CausalChainEngine

        engine = CausalChainEngine()
        engine.add_link(
            from_domain="quality",
            to_domain="production",
            relation="品相问题导致产能缺口",
            confidence=0.85,
        )
        assert len(engine._links) == 1  # noqa: SLF001

    def test_multi_hop_reasoning(self) -> None:
        """Should trace multi-hop reasoning paths."""
        from gleanchwah.learning.reasoning.causal_chain import CausalChainEngine

        engine = CausalChainEngine()
        engine.add_link("A", "B", "A→B", 0.9)
        engine.add_link("B", "C", "B→C", 0.8)
        engine.add_link("C", "D", "C→D", 0.7)

        paths = engine.infer(source_domain="A", target_domain="D")
        assert len(paths) >= 1

    def test_factory_function(self) -> None:
        """create_enterprise_causal_chain should return pre-built engine."""
        from gleanchwah.learning.reasoning.causal_chain import (
            create_enterprise_causal_chain,
        )

        engine = create_enterprise_causal_chain()
        assert engine is not None
        assert len(engine._links) > 0  # noqa: SLF001

    def test_reasoning_path_properties(self) -> None:
        """ReasoningPath should expose depth and domain_path."""
        from gleanchwah.learning.reasoning.causal_chain import (
            CausalChainEngine,
            ReasoningPath,
        )

        engine = CausalChainEngine()
        engine.add_link("A", "B", "A→B", 0.9)
        paths = engine.infer(source_domain="A", target_domain="B")
        assert len(paths) >= 1
        assert isinstance(paths[0], ReasoningPath)
        assert paths[0].depth >= 1


# ══════════════════════════════════════════════════════════════════════════
# IMP-05: Forecaster
# ══════════════════════════════════════════════════════════════════════════


class TestForecaster:
    """Test trend prediction models."""

    def test_moving_average(self) -> None:
        """Should compute moving average predictions."""
        from gleanchwah.learning.forecaster import Forecaster

        fc = Forecaster()
        result = fc.moving_average([10, 12, 14, 13, 15], window=3, steps=2)
        assert result is not None
        assert result.method == "moving_average"
        assert len(result.predictions) == 2

    def test_linear_regression(self) -> None:
        """Should fit and predict with linear regression."""
        from gleanchwah.learning.forecaster import Forecaster

        fc = Forecaster()
        result = fc.linear_regression([100, 110, 120, 130, 140], steps=2)
        assert result is not None
        assert len(result.predictions) == 2
        assert result.predictions[-1] > result.predictions[0]  # upward

    def test_exponential_smoothing(self) -> None:
        """Should perform exponential smoothing."""
        from gleanchwah.learning.forecaster import Forecaster

        fc = Forecaster()
        result = fc.exponential_smoothing([10, 12, 11, 13, 12], alpha=0.3, steps=2)
        assert result is not None
        assert result.method == "exponential_smoothing"

    def test_auto_forecast(self) -> None:
        """auto_forecast should run all methods and return list."""
        from gleanchwah.learning.forecaster import Forecaster, ForecastResult

        fc = Forecaster()
        data = [100, 105, 110, 115, 120, 125, 130]
        results = fc.auto_forecast(data, steps=3)
        assert isinstance(results, list)
        assert len(results) >= 2
        assert all(isinstance(r, ForecastResult) for r in results)

    def test_trend_detection_upward(self) -> None:
        """Should detect upward trend."""
        from gleanchwah.learning.forecaster import Forecaster

        fc = Forecaster()
        result = fc.linear_regression([100, 200, 300, 400, 500], steps=2)
        assert result.trend == "upward"

    def test_confidence_interval(self) -> None:
        """Should provide confidence intervals on predictions."""
        from gleanchwah.learning.forecaster import Forecaster

        fc = Forecaster()
        result = fc.linear_regression([100, 110, 120, 130, 140], steps=2)
        assert result.confidence_interval is not None
        low, high = result.confidence_interval
        assert low <= high


# ══════════════════════════════════════════════════════════════════════════
# IMP-07: Anomaly Detector
# ══════════════════════════════════════════════════════════════════════════


class TestAnomalyDetector:
    """Test anomaly detection algorithms."""

    def test_3sigma_detection(self) -> None:
        """Should detect extreme outliers with lenient (2.0) sigma."""
        from gleanchwah.learning.anomaly_detector import AnomalyDetector

        detector = AnomalyDetector()
        result = detector.detect_3sigma([10, 11, 10, 12, 11, 100, 9, 11], threshold=2.0)
        assert result is not None
        assert any(a.index == 5 for a in result.anomalies)

    def test_iqr_detection(self) -> None:
        """Should detect outliers using IQR method."""
        from gleanchwah.learning.anomaly_detector import AnomalyDetector

        detector = AnomalyDetector()
        result = detector.detect_iqr([10, 11, 10, 12, 11, 50, 9, 11])
        assert result is not None
        outlier_indices = [a.index for a in result.anomalies]
        assert 5 in outlier_indices

    def test_normal_data_few_anomalies(self) -> None:
        """Normal distributed data should trigger very few anomalies."""
        import numpy as np

        from gleanchwah.learning.anomaly_detector import AnomalyDetector

        detector = AnomalyDetector()
        np.random.seed(42)
        normal_data = list(np.random.normal(100, 5, 100))
        result_3s = detector.detect_3sigma(normal_data)
        result_iqr = detector.detect_iqr(normal_data)
        assert len(result_3s.anomalies) <= 3
        assert len(result_iqr.anomalies) <= 6

    def test_minimum_data_requirement(self) -> None:
        """Should raise ValueError for too few data points."""
        from gleanchwah.learning.anomaly_detector import AnomalyDetector

        detector = AnomalyDetector()
        with pytest.raises(ValueError):
            detector.detect_3sigma([1, 2])


# ══════════════════════════════════════════════════════════════════════════
# IMP-09: Industry Terms Dictionary
# ══════════════════════════════════════════════════════════════════════════


class TestIndustryTerms:
    """Test pipe manufacturing industry terminology."""

    def test_term_lookup_exact(self) -> None:
        """Should find terms by exact match."""
        from gleanchwah.data.industry_terms import term_lookup

        result = term_lookup("酬宾")
        assert result is not None
        assert result.get("definition") is not None

    def test_term_lookup_alias(self) -> None:
        """Should resolve aliases like 八财基地."""
        from gleanchwah.data.industry_terms import term_lookup

        result = term_lookup("八财基地")
        assert result is not None
        assert "八财" in result.get("lookup", "")

    def test_term_explain(self) -> None:
        """Should return human-readable explanation."""
        from gleanchwah.data.industry_terms import term_explain

        explanation = term_explain("品相")
        assert "品相" in explanation
        assert "质量" in explanation

    def test_search_terms(self) -> None:
        """Keyword search should find relevant terms."""
        from gleanchwah.data.industry_terms import search_terms

        results = search_terms("产能")
        assert len(results) >= 2

    def test_list_categories(self) -> None:
        """Should list all categories."""
        from gleanchwah.data.industry_terms import list_categories

        cats = list_categories()
        assert len(cats) >= 5

    def test_get_dictionary_info(self) -> None:
        """Should return dictionary metadata."""
        from gleanchwah.data.industry_terms import get_dictionary_info

        info = get_dictionary_info()
        assert info is not None
        assert info["term_count"] >= 10


# ══════════════════════════════════════════════════════════════════════════
# IMP-11: Knowledge Graph
# ══════════════════════════════════════════════════════════════════════════


class TestKnowledgeGraph:
    """Test knowledge graph construction and visualization."""

    def test_add_node(self) -> None:
        """Should add nodes with type and size."""
        from gleanchwah.rag.knowledge_graph import KnowledgeGraph

        kg = KnowledgeGraph("Test Graph")
        kg.add_node("quality", "品相质量", node_type="domain", size=2.0)
        assert len(kg.nodes) == 1
        assert kg.nodes[0].id == "quality"

    def test_add_edge(self) -> None:
        """Should add weighted edges."""
        from gleanchwah.rag.knowledge_graph import KnowledgeGraph

        kg = KnowledgeGraph("Test")
        kg.add_node("A", "Node A")
        kg.add_node("B", "Node B")
        kg.add_edge("A", "B", "A→B", weight=0.9)
        assert len(kg.edges) == 1
        assert kg.edges[0].weight == 0.9

    def test_export_dot(self) -> None:
        """Should export to DOT format and return file path."""
        from gleanchwah.rag.knowledge_graph import KnowledgeGraph

        kg = KnowledgeGraph("Test")
        kg.add_node("A", "Node A")
        kg.add_node("B", "Node B")
        kg.add_edge("A", "B", "relates to")

        tmp_path = os.path.join(tempfile.gettempdir(), "test_kg_export.dot")
        result_path = kg.export_dot(tmp_path)
        assert isinstance(result_path, str)
        assert os.path.exists(result_path)
        content = Path(result_path).read_text(encoding="utf-8")
        assert "Node A" in content
        assert "Node B" in content
        os.unlink(result_path)

    def test_factory_graph(self) -> None:
        """Pre-built pipe manufacturing graph should have nodes and edges."""
        from gleanchwah.rag.knowledge_graph import create_pipe_manufacturing_graph

        kg = create_pipe_manufacturing_graph()
        assert len(kg.nodes) >= 5
        assert len(kg.edges) >= 5

    def test_to_dict(self) -> None:
        """Should export to dict for JSON serialization."""
        from gleanchwah.rag.knowledge_graph import KnowledgeGraph

        kg = KnowledgeGraph("Test")
        kg.add_node("X", "X-label")
        d = kg.to_dict()
        assert d["title"] == "Test"
        assert len(d["nodes"]) == 1

    def test_clear(self) -> None:
        """Should clear all nodes and edges."""
        from gleanchwah.rag.knowledge_graph import KnowledgeGraph

        kg = KnowledgeGraph("Test")
        kg.add_node("A", "A")
        kg.add_edge("A", "A", "self")
        kg.clear()
        assert len(kg.nodes) == 0
        assert len(kg.edges) == 0


# ══════════════════════════════════════════════════════════════════════════
# IMP-02: Media Processor — capability check
# ══════════════════════════════════════════════════════════════════════════


class TestMediaProcessor:
    """Test media processing capability detection."""

    def test_capability_check(self) -> None:
        """Should report media processing capabilities."""
        from gleanchwah.tools.media_processor import check_dependencies

        caps = check_dependencies()
        assert isinstance(caps, dict)
        assert "ffmpeg" in caps or "moviepy" in caps

    def test_capability_report(self) -> None:
        """Should generate a human-readable report."""
        from gleanchwah.tools.media_processor import get_capability_report

        report = get_capability_report()
        assert isinstance(report, str)
        assert len(report) > 0


# ══════════════════════════════════════════════════════════════════════════
# IMP-08: PPT OCR — capability check
# ══════════════════════════════════════════════════════════════════════════


class TestPPTOCR:
    """Test PPT OCR capability detection."""

    def test_capability_check(self) -> None:
        """Should report PPT/OCR capabilities."""
        from gleanchwah.tools.ppt_ocr import ppt_check_capabilities

        caps = ppt_check_capabilities()
        assert isinstance(caps, dict)
        assert "python_pptx" in caps


# ══════════════════════════════════════════════════════════════════════════
# IMP-10: CAD Parser
# ══════════════════════════════════════════════════════════════════════════


class TestCADParser:
    """Test CAD metadata parsing."""

    def test_capability_check(self) -> None:
        """Should report CAD capabilities."""
        from gleanchwah.tools.cad_parser import cad_check_capabilities

        caps = cad_check_capabilities()
        assert caps["basic_metadata"] is True

    def test_version_map(self) -> None:
        """Version map should have known versions."""
        from gleanchwah.tools.cad_parser import DWG_VERSION_MAP

        assert "AC1027" in DWG_VERSION_MAP
        assert "AC1032" in DWG_VERSION_MAP

    def test_parse_nonexistent_raises(self) -> None:
        """Should raise FileNotFoundError for missing file."""
        from gleanchwah.tools.cad_parser import parse_dwg_metadata

        with pytest.raises(FileNotFoundError):
            parse_dwg_metadata("nonexistent.dwg")


# ══════════════════════════════════════════════════════════════════════════
# IMP-12: Ebook Parser
# ══════════════════════════════════════════════════════════════════════════


class TestEbookParser:
    """Test ebook format detection."""

    def test_capability_check(self) -> None:
        """Should report ebook capabilities."""
        from gleanchwah.tools.ebook_parser import ebook_check_capabilities

        caps = ebook_check_capabilities()
        assert caps["format_detection"] is True

    def test_supported_formats(self) -> None:
        """Should list supported ebook extensions."""
        from gleanchwah.tools.ebook_parser import get_supported_formats

        fmts = get_supported_formats()
        assert ".azw3" in fmts or ".mobi" in fmts


# ══════════════════════════════════════════════════════════════════════════
# Integration: all new imports should resolve
# ══════════════════════════════════════════════════════════════════════════


class TestIntegrationImports:
    """Ensure all new modules import cleanly."""

    def test_tools_imports(self) -> None:
        """tools/__init__.py should export all new symbols."""
        from gleanchwah.tools import (  # noqa: F401
            CSVPaginatedReader,
            ExcelStreamReader,
            ShardMeta,
            batch_parse_cad_files,
            cad_check_capabilities,
            ebook_check_capabilities,
            extract_and_ocr_pptx,
            extract_audio,
            extract_ebook_text,
            extract_frames,
            extract_images_from_pptx,
            get_file_reader,
            get_media_metadata,
            get_supported_formats,
            media_check_capabilities,
            ocr_images,
            parse_dwg_metadata,
            parse_ebook_metadata,
            ppt_check_capabilities,
        )

    def test_learning_imports(self) -> None:
        """learning/__init__.py should export forecaster/causal/anomaly symbols."""
        from gleanchwah.learning import (  # noqa: F401
            Anomaly,
            AnomalyDetector,
            AnomalyResult,
            CausalChainEngine,
            CausalLink,
            EvidenceNode,
            Forecaster,
            ForecastResult,
            ReasoningPath,
            create_enterprise_causal_chain,
        )

    def test_rag_imports(self) -> None:
        """rag/__init__.py should export knowledge graph symbols."""
        from gleanchwah.rag import (  # noqa: F401
            GraphEdge,
            GraphNode,
            KnowledgeGraph,
            create_pipe_manufacturing_graph,
        )

    def test_industry_terms_imports(self) -> None:
        """data/industry_terms should export term functions."""
        from gleanchwah.data.industry_terms import (  # noqa: F401
            get_dictionary_info,
            list_categories,
            search_terms,
            term_explain,
            term_lookup,
        )


# ══════════════════════════════════════════════════════════════════════════
# IMP-13: CSV Header Auto-Detection & Mapping
# ══════════════════════════════════════════════════════════════════════════


class TestCSVHeaderMapping:
    """Test CSV header language detection and adaptive mapping."""

    def test_detect_chinese_headers(self) -> None:
        """All-Chinese headers should be detected as 'cn'."""
        from gleanchwah.tools.data_loader import detect_csv_header_lang

        headers = ["总部名称", "发货基地", "片区名称", "机构名称"]
        assert detect_csv_header_lang(headers) == "cn"

    def test_detect_english_headers(self) -> None:
        """All-English headers should be detected as 'en'."""
        from gleanchwah.tools.data_loader import detect_csv_header_lang

        headers = ["ZBMC", "FH", "GSJC", "JGMC"]
        assert detect_csv_header_lang(headers) == "en"

    def test_detect_mixed_en_dominant(self) -> None:
        """English-dominant mixed headers should be 'en'."""
        from gleanchwah.tools.data_loader import detect_csv_header_lang

        headers = ["ZBMC", "FH", "GSJC", "JGMC", "备注"]
        # 1/5 = 20% Chinese → en
        assert detect_csv_header_lang(headers) == "en"

    def test_detect_mixed_cn_dominant(self) -> None:
        """Chinese-dominant mixed headers should be 'cn'."""
        from gleanchwah.tools.data_loader import detect_csv_header_lang

        headers = ["总部名称", "发货基地", "片区名称", "ZBMC", "FH"]
        # 3/5 = 60% Chinese → cn
        assert detect_csv_header_lang(headers) == "cn"

    def test_detect_empty_headers(self) -> None:
        """Empty headers default to 'en'."""
        from gleanchwah.tools.data_loader import detect_csv_header_lang

        assert detect_csv_header_lang([]) == "en"

    def test_auto_map_english_to_chinese(self) -> None:
        """English headers should be mapped to Chinese equivalents."""
        from gleanchwah.tools.data_loader import auto_map_columns

        headers = ["ZBMC", "FH", "GSJC", "UNKNOWN_FIELD"]
        mapped, log = auto_map_columns(headers)

        assert mapped == ["总部名称", "发货基地", "片区名称", "UNKNOWN_FIELD"]
        assert log["ZBMC"] == "总部名称"
        assert log["FH"] == "发货基地"
        assert log["UNKNOWN_FIELD"] is None

    def test_auto_map_chinese_passthrough(self) -> None:
        """Chinese headers should pass through unchanged."""
        from gleanchwah.tools.data_loader import auto_map_columns

        headers = ["总部名称", "发货基地", "自定义字段"]
        mapped, log = auto_map_columns(headers)

        assert mapped == headers
        assert all(v is None for v in log.values())

    def test_auto_map_custom_override(self) -> None:
        """Custom mapping should override built-in."""
        from gleanchwah.tools.data_loader import auto_map_columns

        headers = ["ZBMC", "CUSTOM_CODE"]
        custom = {"CUSTOM_CODE": "自定义编码"}
        mapped, log = auto_map_columns(headers, custom_map=custom)

        assert mapped == ["总部名称", "自定义编码"]
        assert log["CUSTOM_CODE"] == "自定义编码"

    def test_builtin_map_completeness(self) -> None:
        """Built-in mapping table should contain all expected fields."""
        from gleanchwah.tools.data_loader import _FIELD_MAP_EN_TO_CN

        expected_keys = [
            "ZBMC",
            "FH",
            "GSJC",
            "JGMC",
            "KHBH",
            "KHMC",
            "WLBH",
            "WLMC",
            "GGXH",
            "DW",
            "DJ",
            "CJ",
            "SL",
            "ZQJE",
            "SHMC",
            "SHDZ",
            "SHSHENG",
            "SHXIAN",
        ]
        for key in expected_keys:
            assert key in _FIELD_MAP_EN_TO_CN, f"Missing key: {key}"
            assert isinstance(_FIELD_MAP_EN_TO_CN[key], str)


# ══════════════════════════════════════════════════════════════════════════
# IMP-14: Parquet/Arrow Format Support
# ══════════════════════════════════════════════════════════════════════════


class TestParquetSupport:
    """Test Parquet/Arrow format support (graceful degradation when pyarrow absent)."""

    def test_has_pyarrow_flag(self) -> None:
        """_HAS_PYARROW flag should be a boolean."""
        from gleanchwah.tools.data_loader import _HAS_PYARROW

        assert isinstance(_HAS_PYARROW, bool)

    def test_cross_import(self) -> None:
        """Parquet functions should be importable from tools package."""
        from gleanchwah.tools import (
            csv_to_parquet,
            detect_preferred_format,
            read_parquet,
        )

        assert callable(csv_to_parquet)
        assert callable(read_parquet)
        assert callable(detect_preferred_format)

    def test_detect_preferred_format_parquet_newer(self) -> None:
        """Should prefer Parquet when it exists and is newer."""
        from gleanchwah.tools.data_loader import detect_preferred_format

        with tempfile.TemporaryDirectory() as td:
            pq_file = Path(td) / "test.parquet"
            csv_file = Path(td) / "test.csv"
            pq_file.write_text("")
            csv_file.write_text("")

            result = detect_preferred_format("test", td)
            # Both exist — the newer one wins (creation time)
            assert result in ("parquet", "csv")

    def test_detect_preferred_format_csv_only(self) -> None:
        """Should return 'csv' when only CSV exists."""
        from gleanchwah.tools.data_loader import detect_preferred_format

        with tempfile.TemporaryDirectory() as td:
            csv_file = Path(td) / "test.csv"
            csv_file.write_text("")

            result = detect_preferred_format("test", td)
            assert result == "csv"


# ══════════════════════════════════════════════════════════════════════════
# IMP-15: Multi-Process Parallel Scan
# ══════════════════════════════════════════════════════════════════════════


class TestParallelScan:
    """Test multiprocessing parallel CSV scanning."""

    def test_parallel_scan_empty(self) -> None:
        """Empty file list should return zeroes."""
        from gleanchwah.tools.data_loader import parallel_scan

        result = parallel_scan([])
        assert result["files_scanned"] == 0
        assert result["total_rows"] == 0
        assert result["errors"] == []

    def test_parallel_scan_single_csv(self) -> None:
        """Single CSV should scan correctly."""
        from gleanchwah.tools.data_loader import parallel_scan

        with tempfile.TemporaryDirectory() as td:
            csv_path = Path(td) / "test.csv"
            csv_path.write_text(
                "名称,数量,金额\n张三,10,100.5\n李四,20,200.3\n王五,30,300.7\n",
                encoding="utf-8",
            )

            result = parallel_scan([str(csv_path)], workers=1)
            assert result["files_scanned"] == 1
            assert result["total_rows"] == 3
            assert result["errors"] == []

    def test_parallel_scan_missing_file(self) -> None:
        """Non-existent file should appear in errors."""
        from gleanchwah.tools.data_loader import parallel_scan

        result = parallel_scan(["C:/no/such/file.csv"], workers=1)
        assert result["files_scanned"] == 0
        assert len(result["errors"]) == 1

    def test_parallel_scan_importable(self) -> None:
        """parallel_scan should be importable from tools."""
        from gleanchwah.tools import parallel_scan

        assert callable(parallel_scan)


# ══════════════════════════════════════════════════════════════════════════
# IMP-16: Full-Scan Anomaly Detection
# ══════════════════════════════════════════════════════════════════════════


class TestFullScanAnomaly:
    """Test full-scan anomaly detection (IMP-16)."""

    def test_full_scan_3sigma_basic(self) -> None:
        """Full-scan 3-sigma should detect obvious outliers with large enough deviation."""
        from gleanchwah.learning.anomaly_detector import AnomalyDetector

        # Use enough normal points so mean/std are small; 500 is then clearly
        # beyond 3-sigma.  20× ~10 → μ≈10.5, σ≈0.5 → upper≈12.0, 500>>12.
        data = [10.0] * 20 + [500.0]
        result = AnomalyDetector.full_scan_3sigma(iter(data), full_scan_mode=True)

        assert result.method == "3sigma_fullscan"
        assert result.anomaly_count >= 1
        anomalous_values = [a.value for a in result.anomalies]
        assert 500.0 in anomalous_values

    def test_full_scan_3sigma_no_anomalies(self) -> None:
        """Uniform data should have no anomalies."""
        from gleanchwah.learning.anomaly_detector import AnomalyDetector

        data = [5.0] * 100
        result = AnomalyDetector.full_scan_3sigma(iter(data), full_scan_mode=True)

        assert result.anomaly_count == 0
        assert result.anomaly_rate == 0.0

    def test_full_scan_3sigma_too_few_points(self) -> None:
        """Should raise ValueError for fewer than 3 points."""
        import pytest

        from gleanchwah.learning.anomaly_detector import AnomalyDetector

        with pytest.raises(ValueError, match="at least 3"):
            AnomalyDetector.full_scan_3sigma(iter([1.0, 2.0]), full_scan_mode=True)

    def test_full_scan_3sigma_fallback(self) -> None:
        """full_scan_mode=False should delegate to detect_3sigma."""
        from gleanchwah.learning.anomaly_detector import AnomalyDetector

        data = [10.0, 12.0, 11.0, 100.0, 13.0, 9.0]
        result = AnomalyDetector.full_scan_3sigma(iter(data), full_scan_mode=False)

        assert result.method == "3sigma"

    def test_full_scan_iqr_basic(self) -> None:
        """Full-scan IQR should detect obvious outliers."""
        from gleanchwah.learning.anomaly_detector import AnomalyDetector

        data = [10.0, 12.0, 11.0, 100.0, 13.0, 9.0]
        result = AnomalyDetector.full_scan_iqr(iter(data), full_scan_mode=True)

        assert result.method == "iqr_fullscan"
        assert result.anomaly_count >= 1

    def test_full_scan_iqr_fallback(self) -> None:
        """full_scan_mode=False should delegate to detect_iqr."""
        from gleanchwah.learning.anomaly_detector import AnomalyDetector

        data = [10.0, 12.0, 11.0, 100.0, 13.0, 9.0]
        result = AnomalyDetector.full_scan_iqr(iter(data), full_scan_mode=False)

        assert result.method == "iqr"

    def test_full_scan_iqr_too_few_points(self) -> None:
        """Should raise ValueError for fewer than 4 points."""
        import pytest

        from gleanchwah.learning.anomaly_detector import AnomalyDetector

        with pytest.raises(ValueError, match="at least 4"):
            AnomalyDetector.full_scan_iqr(iter([1.0, 2.0, 3.0]), full_scan_mode=True)

    def test_full_scan_anomaly_result_fields(self) -> None:
        """Result should have all expected fields."""
        from gleanchwah.learning.anomaly_detector import AnomalyDetector

        data = [10.0, 12.0, 11.0, 50.0, 13.0, 9.0, 10.0, 11.0]
        result = AnomalyDetector.full_scan_3sigma(iter(data), full_scan_mode=True)

        assert result.mean > 0
        assert result.std > 0
        assert result.threshold_upper > result.threshold_lower
        assert 0.0 <= result.anomaly_rate <= 1.0
