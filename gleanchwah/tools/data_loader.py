"""Data loading utilities for large files — streaming Excel, chunked CSV, paginated reads.

Provides:
- ExcelStreamReader: openpyxl read_only for files >50MB with automatic sharding
- CSVPaginatedReader: chunked CSV reading with encoding auto-detection
- get_file_reader(): automatic dispatch based on file type and size
"""

from __future__ import annotations

import csv
import logging
import multiprocessing
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ── Optional dependency detection ───────────────────────────────────────

try:
    import openpyxl  # noqa: F401

    _HAS_OPENPYXL = True
except ImportError:
    _HAS_OPENPYXL = False

# ── Constants ───────────────────────────────────────────────────────────

LARGE_FILE_THRESHOLD_BYTES: int = 50 * 1024 * 1024  # 50 MB
EXCEL_ROW_LIMIT: int = 1_000_000  # 1M rows triggers automatic sharding
DEFAULT_CHUNK_ROWS: int = 100_000
ENCODING_CANDIDATES: tuple[str, ...] = (
    "utf-8-sig",
    "utf-8",
    "gbk",
    "gb18030",
    "latin-1",
)


# ── IMP-01: Excel Streaming Reader ──────────────────────────────────────


class ShardMeta:
    """Metadata for a single shard of a large Excel file."""

    def __init__(
        self,
        shard_index: int,
        total_shards: int,
        row_start: int,
        row_end: int,
        sheet_name: str = "",
    ) -> None:
        self.shard_index = shard_index
        self.total_shards = total_shards
        self.row_start = row_start
        self.row_end = row_end
        self.sheet_name = sheet_name

    def to_dict(self) -> dict[str, Any]:
        return {
            "shard_index": self.shard_index,
            "total_shards": self.total_shards,
            "row_start": self.row_start,
            "row_end": self.row_end,
            "sheet_name": self.sheet_name,
        }


class ExcelStreamReader:
    """Streaming Excel reader using openpyxl read_only mode.

    Automatically switches to streaming for files >50MB or >1M rows.
    Returns shard metadata alongside row data.

    Usage::

        reader = ExcelStreamReader("large.xlsx")
        for shard in reader.iter_shards(chunk_size=100000):
            for row in shard["rows"]:
                process(row)
    """

    def __init__(self, file_path: str | Path) -> None:
        self._path = Path(file_path)
        if not self._path.exists():
            raise FileNotFoundError(f"File not found: {self._path}")
        if not _HAS_OPENPYXL:
            raise ImportError(
                "openpyxl is required for ExcelStreamReader. Install with: pip install openpyxl"
            )
        self._file_size = self._path.stat().st_size
        self._is_large = self._file_size > LARGE_FILE_THRESHOLD_BYTES

    @property
    def file_size_mb(self) -> float:
        return self._file_size / (1024 * 1024)

    @property
    def is_large(self) -> bool:
        return self._is_large

    def _count_rows(self, sheet) -> int:
        """Quick row count for a read_only sheet (reads all rows once)."""
        count = 0
        for _ in sheet.iter_rows(values_only=True):
            count += 1
        return count

    def _open_sheet(self, sheet_name: str | None = None):
        """Open workbook in read_only mode and return the target sheet."""
        wb = openpyxl.load_workbook(self._path, read_only=True, data_only=True)
        ws = wb[sheet_name] if sheet_name else wb.active
        return wb, ws

    def get_metadata(self) -> dict[str, Any]:
        """Return file-level metadata: sheet names, dimensions estimates."""
        wb = openpyxl.load_workbook(self._path, read_only=True, data_only=True)
        sheets_info = {}
        for name in wb.sheetnames:
            ws = wb[name]
            sheets_info[name] = {
                "dimensions": str(ws.dimensions) if ws.dimensions else "unknown",
                "max_row": ws.max_row or "unknown",
                "max_column": ws.max_column or "unknown",
            }
        wb.close()
        return {
            "file_path": str(self._path),
            "file_size_mb": round(self.file_size_mb, 2),
            "is_large": self._is_large,
            "sheets": sheets_info,
        }

    def iter_shards(
        self,
        chunk_size: int = DEFAULT_CHUNK_ROWS,
        sheet_name: str | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Yield shards of rows from the Excel file.

        Each shard is a dict:
            {"meta": ShardMeta.to_dict(), "rows": list[tuple], "headers": list[str]}

        Args:
            chunk_size: Number of data rows per shard (default 100,000).
            sheet_name: Target sheet name; uses active sheet if None.
        """
        wb, ws = self._open_sheet(sheet_name)

        # Read headers from the first row
        headers: list[str] = []
        row_iter = ws.iter_rows(values_only=True)
        try:
            first_row = next(row_iter)
            headers = [str(c) if c is not None else f"col_{i}" for i, c in enumerate(first_row)]
        except StopIteration:
            wb.close()
            return  # empty sheet

        # Count total rows to calculate shard count
        remaining_rows = []
        total_data_rows = 0
        for row in row_iter:
            remaining_rows.append(row)
            total_data_rows += 1

        total_shards = max(1, (total_data_rows + chunk_size - 1) // chunk_size)

        for shard_idx in range(total_shards):
            start = shard_idx * chunk_size
            end = min(start + chunk_size, total_data_rows)
            shard_rows = remaining_rows[start:end]

            meta = ShardMeta(
                shard_index=shard_idx,
                total_shards=total_shards,
                row_start=start + 2,  # +2 because row 1 is header, data starts at row 2
                row_end=end + 1,
                sheet_name=sheet_name or wb.sheetnames[0],
            )

            yield {
                "meta": meta.to_dict(),
                "headers": headers,
                "rows": shard_rows,
            }

            logger.debug(
                "Shard %d/%d: rows %d-%d (%d rows)",
                shard_idx + 1,
                total_shards,
                meta.row_start,
                meta.row_end,
                len(shard_rows),
            )

        wb.close()

    def iter_rows_streaming(
        self,
        sheet_name: str | None = None,
    ) -> Iterator[tuple[Any, ...]]:
        """Low-level streaming row iterator (no sharding, no in-memory buffering).

        Use this for true streaming when you want to process one row at a time.
        """
        wb, ws = self._open_sheet(sheet_name)
        row_iter = ws.iter_rows(values_only=True)
        try:
            next(row_iter)  # skip header
        except StopIteration:
            pass
        yield from row_iter
        wb.close()


# ── IMP-04: CSV Paginated Reader ────────────────────────────────────────


class CSVPaginatedReader:
    """Paginated CSV reader with encoding auto-detection.

    Supports chunked reading via ``chunksize`` parameter (unlike pd.read_excel).
    Returns pagination metadata alongside data.

    Usage::

        reader = CSVPaginatedReader("large.csv")
        for page in reader.iter_pages(chunksize=50000):
            print(f"Page {page['meta']['page_num']}: {len(page['rows'])} rows")
    """

    def __init__(self, file_path: str | Path) -> None:
        self._path = Path(file_path)
        if not self._path.exists():
            raise FileNotFoundError(f"File not found: {self._path}")
        self._encoding = self._detect_encoding()

    def _detect_encoding(self) -> str:
        """Auto-detect CSV encoding by trying common candidates."""
        for enc in ENCODING_CANDIDATES:
            try:
                with open(self._path, encoding=enc) as f:
                    f.read(4096)
                return enc
            except (UnicodeDecodeError, UnicodeError):
                continue
        return "latin-1"  # fallback

    @property
    def encoding(self) -> str:
        return self._encoding

    def _count_lines(self) -> int:
        """Count total lines (including header) in the CSV."""
        count = 0
        with open(self._path, encoding=self._encoding) as f:
            for _ in f:
                count += 1
        return count

    def get_metadata(self) -> dict[str, Any]:
        """Return file metadata including column names and row estimate."""
        total_lines = self._count_lines()
        with open(self._path, encoding=self._encoding) as f:
            reader = csv.reader(f)
            try:
                headers = next(reader)
            except StopIteration:
                headers = []
        return {
            "file_path": str(self._path),
            "file_size_mb": round(self._path.stat().st_size / (1024 * 1024), 2),
            "encoding": self._encoding,
            "total_lines": total_lines,
            "data_rows": max(0, total_lines - 1),
            "headers": headers,
            "column_count": len(headers),
        }

    def iter_pages(
        self,
        chunksize: int = DEFAULT_CHUNK_ROWS,
    ) -> Iterator[dict[str, Any]]:
        """Yield pages of CSV data with metadata.

        Each page dict: {"meta": {...}, "rows": list[list[str]]}

        Args:
            chunksize: Number of data rows per page.
        """
        meta = self.get_metadata()
        total_data = meta["data_rows"]
        total_pages = max(1, (total_data + chunksize - 1) // chunksize)

        with open(self._path, encoding=self._encoding) as f:
            reader = csv.reader(f)
            headers = next(reader)  # skip header

            for page_num in range(total_pages):
                page_rows: list[list[str]] = []
                for _ in range(chunksize):
                    try:
                        page_rows.append(next(reader))
                    except StopIteration:
                        break

                if not page_rows:
                    break

                yield {
                    "meta": {
                        "page_num": page_num + 1,
                        "total_pages": total_pages,
                        "rows_in_page": len(page_rows),
                        "total_data_rows": total_data,
                        "headers": headers,
                    },
                    "rows": page_rows,
                }

    def get_summary(
        self,
        chunksize: int = DEFAULT_CHUNK_ROWS,
        max_sample_rows: int = 100,
    ) -> dict[str, Any]:
        """Return pagination info + first-page data sample without loading entire file.

        Useful as a lightweight "peek" before deciding how to process.
        """
        meta = self.get_metadata()
        sample_rows: list[list[str]] = []

        with open(self._path, encoding=self._encoding) as f:
            reader = csv.reader(f)
            next(reader)  # skip header
            for i, row in enumerate(reader):
                if i < max_sample_rows:
                    sample_rows.append(row)
                else:
                    break

        return {
            "meta": meta,
            "sample_rows": sample_rows,
            "sample_count": len(sample_rows),
        }


# ── File Reader Dispatch ────────────────────────────────────────────────


def get_file_reader(
    file_path: str | Path,
) -> ExcelStreamReader | CSVPaginatedReader:
    """Automatically dispatch to the right reader based on file extension.

    Returns:
        ExcelStreamReader for .xlsx/.xlsm/.xls,
        CSVPaginatedReader for .csv/.tsv.

    Raises:
        ValueError: Unsupported file type.
    """
    path = Path(file_path)
    suffix = path.suffix.lower()
    if suffix in (".xlsx", ".xlsm", ".xls"):
        return ExcelStreamReader(path)
    if suffix in (".csv", ".tsv"):
        return CSVPaginatedReader(path)
    raise ValueError(f"Unsupported file type: {suffix}. Use .xlsx/.csv/.tsv.")


# ── IMP-13: CSV Header Auto-Detection & Adaptive Mapping ─────────────────

# Mapping table from English field names to Chinese (based on 发货2410-2412.csv)
_FIELD_MAP_EN_TO_CN: dict[str, str] = {
    "ZBMC": "总部名称",
    "FH": "发货基地",
    "GSJC": "片区名称",
    "JGMC": "机构名称",
    "KHBH": "客户编号",
    "KHMC": "客户名称",
    "WLBH": "物料编号",
    "WLMC": "物料名称",
    "GGXH": "规格型号",
    "DW": "单位",
    "DJ": "报价",
    "CJ": "出厂价",
    "SL": "数量",
    "ZQJE": "折前金额",
    "SHMC": "收货名称",
    "SHDZ": "收货地址",
    "SHSHENG": "省",
    "SHXIAN": "县",
}

# Reverse mapping: Chinese → English
_FIELD_MAP_CN_TO_EN: dict[str, str] = {v: k for k, v in _FIELD_MAP_EN_TO_CN.items()}

# Chinese character ranges for header language detection
_CHINESE_CHAR_START: int = 0x4E00
_CHINESE_CHAR_END: int = 0x9FFF


def _is_chinese_char(ch: str) -> bool:
    """Check if a single character falls within CJK Unified Ideographs."""
    return _CHINESE_CHAR_START <= ord(ch) <= _CHINESE_CHAR_END


def detect_csv_header_lang(headers: list[str]) -> str:
    """Auto-detect whether CSV column headers are Chinese or English.

    Heuristic: if ≥50% of headers contain at least one Chinese character,
    the header language is 'cn'; otherwise 'en'.

    Args:
        headers: List of column header strings.

    Returns:
        'cn' for Chinese headers, 'en' for English headers.
    """
    if not headers:
        return "en"
    chinese_count = sum(1 for h in headers if any(_is_chinese_char(c) for c in str(h)))
    ratio = chinese_count / len(headers)
    return "cn" if ratio >= 0.5 else "en"


def auto_map_columns(
    headers: list[str],
    custom_map: dict[str, str] | None = None,
) -> tuple[list[str], dict[str, str | None]]:
    """Auto-map English column headers to standard Chinese field names.

    First detects header language via ``detect_csv_header_lang()``.
    If headers are English, maps each header through the built-in or custom
    mapping table. Unmatched headers are kept as-is.

    Args:
        headers: Original column header strings.
        custom_map: Optional custom English→Chinese mapping override.
                    Merged on top of the built-in map.

    Returns:
        Tuple of (mapped_headers, mapping_log) where mapping_log maps
        each original header to its mapped Chinese name (or None if unmapped).
    """
    lang = detect_csv_header_lang(headers)
    mapping_log: dict[str, str | None] = {}

    if lang == "cn":
        # Already Chinese — log as identity
        for h in headers:
            mapping_log[h] = None
        return list(headers), mapping_log

    # English → use mapping table
    effective_map = dict(_FIELD_MAP_EN_TO_CN)
    if custom_map:
        effective_map.update(custom_map)

    mapped: list[str] = []
    for h in headers:
        h_str = str(h).strip()
        if h_str in effective_map:
            cn = effective_map[h_str]
            mapped.append(cn)
            mapping_log[h_str] = cn
        else:
            mapped.append(h_str)
            mapping_log[h_str] = None

    logger.info(
        "CSV header mapping: %d/%d headers mapped (en→cn), %d unrecognized",
        sum(1 for v in mapping_log.values() if v is not None),
        len(headers),
        sum(1 for v in mapping_log.values() if v is None),
    )
    return mapped, mapping_log


# ── IMP-14: Parquet / Arrow Format Support ───────────────────────────────

try:
    import pyarrow as pa  # noqa: F401
    import pyarrow.csv as pa_csv  # noqa: F401
    import pyarrow.parquet as pq  # noqa: F401

    _HAS_PYARROW = True
except ImportError:
    _HAS_PYARROW = False


def _require_pyarrow() -> None:
    """Raise ImportError with install hint if pyarrow is missing."""
    if not _HAS_PYARROW:
        raise ImportError(
            "pyarrow is required for Parquet/Arrow support. Install with: pip install pyarrow"
        )


def csv_to_parquet(
    csv_path: str | Path,
    parquet_path: str | Path | None = None,
    compression: str = "snappy",
    batch_size: int = 65536,
) -> Path:
    """Convert a CSV file to Parquet format with streaming.

    Uses pyarrow's streaming CSV reader to avoid loading the entire file
    into memory, then writes to Parquet with the specified compression.

    Args:
        csv_path: Path to the source CSV file.
        parquet_path: Output Parquet path. Defaults to same dir, .parquet suffix.
        compression: Compression codec ('snappy', 'gzip', 'brotli', 'zstd', 'none').
        batch_size: Rows per record batch (default 65536).

    Returns:
        Absolute path of the generated Parquet file.
    """
    _require_pyarrow()

    csv_p = Path(csv_path)
    if parquet_path is None:
        parquet_path = csv_p.with_suffix(".parquet")
    parquet_p = Path(parquet_path)

    # Detect encoding for the CSV
    encoding = CSVPaginatedReader(csv_p).encoding

    read_options = pa_csv.ReadOptions(encoding=encoding)
    parse_options = pa_csv.ParseOptions()
    convert_options = pa_csv.ConvertOptions()

    writer: pq.ParquetWriter | None = None
    try:
        with pa_csv.open_csv(
            csv_p,
            read_options=read_options,
            parse_options=parse_options,
            convert_options=convert_options,
        ) as reader:
            for batch in reader:
                batch = pa.RecordBatch.from_struct_array(batch)
                if writer is None:
                    writer = pq.ParquetWriter(
                        parquet_p,
                        batch.schema,
                        compression=compression,
                    )
                writer.write_batch(batch)

    finally:
        if writer is not None:
            writer.close()

    logger.info(
        "CSV→Parquet: %s → %s (%.2f MB, compression=%s)",
        csv_p.name,
        parquet_p.name,
        parquet_p.stat().st_size / (1024 * 1024),
        compression,
    )
    return parquet_p.resolve()


def read_parquet(
    parquet_path: str | Path,
    columns: list[str] | None = None,
    filters: Any = None,
    limit: int = 0,
) -> list[dict[str, Any]]:
    """Read a Parquet file with optional column selection and row filtering.

    Args:
        parquet_path: Path to the Parquet file.
        columns: Subset of columns to read. None = all columns.
        filters: PyArrow expression(s) for row-level filtering
                 (e.g. ``pc.field("数量") > 10``).
        limit: Max rows to return; 0 means no limit.

    Returns:
        List of dicts, each representing one row.
    """
    _require_pyarrow()

    tbl = pq.read_table(parquet_path, columns=columns, filters=filters)
    if limit > 0:
        tbl = tbl.slice(0, limit)
    return tbl.to_pylist()


def detect_preferred_format(file_stem: str, directory: str | Path) -> str:
    """Auto-detect whether Parquet or CSV should be preferred.

    Checks if both ``<file_stem>.parquet`` and ``<file_stem>.csv`` exist.
    Returns 'parquet' if Parquet file is newer; otherwise 'csv'.
    If only one exists, returns that format.

    Args:
        file_stem: File name without extension.
        directory: Directory to search in.

    Returns:
        Preferred format: 'parquet' or 'csv'.
    """
    d = Path(directory)
    pq_path = d / f"{file_stem}.parquet"
    csv_path = d / f"{file_stem}.csv"

    pq_exists = pq_path.exists()
    csv_exists = csv_path.exists()

    if pq_exists and csv_exists:
        return "parquet" if pq_path.stat().st_mtime >= csv_path.stat().st_mtime else "csv"
    if pq_exists:
        return "parquet"
    return "csv"


# ── IMP-15: Multi-Process Parallel Scan ──────────────────────────────────


def _scan_single_csv(file_path: str) -> dict[str, Any]:
    """Worker function: stream one CSV and return dimension counters.

    This function is picklable and runs in a subprocess.  It returns a dict
    with per-column ``Counter`` objects for the first N string columns and the
    number of rows scanned.

    Args:
        file_path: Absolute path to a single CSV file.

    Returns:
        Dict with 'file', 'rows', 'counters' (dict of column→Counter),
        and 'error' on failure.
    """
    try:
        reader = CSVPaginatedReader(file_path)
        meta = reader.get_metadata()
        headers = meta["headers"]
        if not headers:
            return {"file": file_path, "rows": 0, "counters": {}, "headers": []}

        # Only build counters for the first 10 string-like columns (avoid memory blow-up)
        target_cols = headers[:10]
        col_indices: list[int] = []
        with open(file_path, encoding=reader.encoding) as f:
            csv_reader = csv.reader(f)
            first_row = next(csv_reader, [])
            for ci, _h in enumerate(target_cols):
                if ci < len(first_row):
                    col_indices.append(ci)

        counters: dict[str, Counter[str]] = {
            h: Counter() for h in target_cols if h in headers[: len(col_indices)]
        }
        row_count = 0

        with open(file_path, encoding=reader.encoding) as f:
            csv_reader = csv.reader(f)
            next(csv_reader)  # skip header
            for row in csv_reader:
                row_count += 1
                for col_name, ci in zip(target_cols, col_indices, strict=False):
                    if col_name in counters and ci < len(row):
                        val = row[ci].strip()
                        if val:
                            counters[col_name][val] += 1

        return {
            "file": file_path,
            "rows": row_count,
            "counters": {k: dict(v) for k, v in counters.items()},
            "headers": headers,
        }

    except Exception as exc:
        return {"file": file_path, "rows": 0, "counters": {}, "headers": [], "error": str(exc)}


def parallel_scan(
    file_paths: list[str],
    workers: int | None = None,
) -> dict[str, Any]:
    """Multi-process parallel CSV scanning using ``multiprocessing.Pool``.

    Each worker independently streams one CSV file and returns dimension
    counters.  The main process merges all results.

    Args:
        file_paths: List of absolute paths to CSV files.
        workers: Number of worker processes. Defaults to ``min(cpu_count, len(files))``.

    Returns:
        Dict with:
        - ``files_scanned``: number of files processed.
        - ``total_rows``: total rows across all files.
        - ``merged_counters``: merged Counter dicts across all files.
        - ``per_file``: per-file summary list.
        - ``errors``: list of (file, error) for failed scans.
        - ``elapsed_s``: wall-clock time in seconds.
    """
    if not file_paths:
        return {
            "files_scanned": 0,
            "total_rows": 0,
            "merged_counters": {},
            "per_file": [],
            "errors": [],
            "elapsed_s": 0.0,
        }

    if workers is None:
        workers = min(multiprocessing.cpu_count(), len(file_paths))

    import time

    t0 = time.perf_counter()

    with multiprocessing.Pool(processes=workers) as pool:
        results = pool.map(_scan_single_csv, file_paths)

    elapsed = time.perf_counter() - t0

    files_scanned = 0
    total_rows = 0
    errors: list[tuple[str, str]] = []
    per_file: list[dict[str, Any]] = []

    # Merge counters
    merged: dict[str, Counter[str]] = {}

    for r in results:
        if "error" in r:
            errors.append((r["file"], r["error"]))
            continue
        files_scanned += 1
        rows = r.get("rows", 0)
        total_rows += rows
        per_file.append({"file": r["file"], "rows": rows, "headers": r.get("headers", [])})

        for col_name, counter_dict in r.get("counters", {}).items():
            if col_name not in merged:
                merged[col_name] = Counter()
            merged[col_name].update(counter_dict)

    return {
        "files_scanned": files_scanned,
        "total_rows": total_rows,
        "merged_counters": {k: dict(v.most_common(100)) for k, v in merged.items()},
        "per_file": per_file,
        "errors": errors,
        "elapsed_s": round(elapsed, 2),
    }


def _parse_args() -> Any:
    """CLI argument parser for data_loader demo/tool usage."""
    import argparse

    parser = argparse.ArgumentParser(description="GleanChwah Data Loader Tools")
    parser.add_argument(
        "--parallel",
        action="store_true",
        help="Enable multi-process parallel CSV scanning",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Number of worker processes for parallel scan",
    )
    parser.add_argument(
        "files",
        nargs="*",
        help="CSV files to process",
    )
    return parser.parse_args()


# ── CLI Entry Point ──────────────────────────────────────────────────────


def main() -> None:
    """CLI entry point for data loader tools."""
    args = _parse_args()

    if not args.files:
        print(
            "Usage: python -m gleanchwah.tools.data_loader [--parallel] <file1.csv> [file2.csv ...]"
        )
        return

    if args.parallel:
        result = parallel_scan(args.files, workers=args.workers)
        print(
            f"Scanned {result['files_scanned']} files, {result['total_rows']} rows "
            f"in {result['elapsed_s']:.2f}s"
        )
        if result["errors"]:
            print(f"Errors: {len(result['errors'])}")
            for f, e in result["errors"]:
                print(f"  {f}: {e}")
        for col, counter in sorted(result["merged_counters"].items()):
            print(f"\n{col} (top 10):")
            for val, cnt in sorted(counter.items(), key=lambda x: -x[1])[:10]:
                print(f"  {val}: {cnt}")
    else:
        for fp in args.files:
            reader = CSVPaginatedReader(fp)
            meta = reader.get_metadata()
            print(
                f"{fp}: {meta['data_rows']} rows, {meta['file_size_mb']:.1f} MB, {meta['encoding']}"
            )


if __name__ == "__main__":
    main()


__all__ = [
    "CSVPaginatedReader",
    "ExcelStreamReader",
    "ShardMeta",
    "get_file_reader",
    "LARGE_FILE_THRESHOLD_BYTES",
    # IMP-13
    "detect_csv_header_lang",
    "auto_map_columns",
    "_FIELD_MAP_EN_TO_CN",
    # IMP-14
    "csv_to_parquet",
    "read_parquet",
    "detect_preferred_format",
    "_HAS_PYARROW",
    # IMP-15
    "parallel_scan",
]
