"""Tools module — data loaders, media processors, CAD/ebook parsers, PPT OCR."""

from gleanchwah.tools.cad_parser import (
    batch_parse_cad_files,
    cad_check_capabilities,
    parse_dwg_metadata,
)
from gleanchwah.tools.data_loader import (
    LARGE_FILE_THRESHOLD_BYTES,
    CSVPaginatedReader,
    ExcelStreamReader,
    ShardMeta,
    auto_map_columns,
    csv_to_parquet,
    detect_csv_header_lang,
    detect_preferred_format,
    get_file_reader,
    parallel_scan,
    read_parquet,
)
from gleanchwah.tools.ebook_parser import (
    ebook_check_capabilities,
    extract_ebook_text,
    get_supported_formats,
    parse_ebook_metadata,
)
from gleanchwah.tools.media_processor import (
    extract_audio,
    extract_frames,
    get_media_metadata,
    media_check_capabilities,
)
from gleanchwah.tools.ppt_ocr import (
    extract_and_ocr_pptx,
    extract_images_from_pptx,
    ocr_images,
    ppt_check_capabilities,
)

__all__ = [
    # data_loader
    "CSVPaginatedReader",
    "ExcelStreamReader",
    "LARGE_FILE_THRESHOLD_BYTES",
    "ShardMeta",
    "auto_map_columns",
    "csv_to_parquet",
    "detect_csv_header_lang",
    "detect_preferred_format",
    "get_file_reader",
    "parallel_scan",
    "read_parquet",
    # media_processor
    "extract_audio",
    "extract_frames",
    "get_media_metadata",
    "media_check_capabilities",
    # ppt_ocr
    "extract_and_ocr_pptx",
    "extract_images_from_pptx",
    "ocr_images",
    "ppt_check_capabilities",
    # cad_parser
    "batch_parse_cad_files",
    "cad_check_capabilities",
    "parse_dwg_metadata",
    # ebook_parser
    "ebook_check_capabilities",
    "extract_ebook_text",
    "get_supported_formats",
    "parse_ebook_metadata",
]
