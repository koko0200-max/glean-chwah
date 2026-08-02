"""CAD 文件元数据解析 — DWG File Metadata Parser.

Extracts basic metadata from DWG CAD files without full binary parsing.
Uses file header reading for version/date detection.
Optional libredwg dependency for deeper metadata extraction.
"""

from __future__ import annotations

import logging
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ── Optional dependencies ───────────────────────────────────────────────

_HAS_LIBREDWG: bool = False


def _check_libredwg() -> bool:
    """Check if libredwg command-line tools are available."""
    global _HAS_LIBREDWG
    if _HAS_LIBREDWG:
        return True
    for cmd in ("dwgread", "dwg2dxf"):
        try:
            result = subprocess.run(
                [cmd, "--version"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                _HAS_LIBREDWG = True
                return True
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue
    return False


# ── Constants ───────────────────────────────────────────────────────────

DWG_MAGIC: bytes = b"AC10"
"""DWG file magic bytes (older formats start with AC10)."""

# DWG version → AutoCAD release year mapping
DWG_VERSION_MAP: dict[str, str] = {
    "AC1012": "AutoCAD R13 (1994)",
    "AC1014": "AutoCAD R14 (1997)",
    "AC1015": "AutoCAD 2000/2000i/2002",
    "AC1018": "AutoCAD 2004/2005/2006",
    "AC1021": "AutoCAD 2007/2008/2009",
    "AC1024": "AutoCAD 2010/2011/2012",
    "AC1027": "AutoCAD 2013/2014/2015/2016/2017",
    "AC1032": "AutoCAD 2018/2019/2020/2021/2022/2023/2024",
}

SUPPORTED_EXTENSIONS: set[str] = {".dwg", ".dxf"}


# ── Public API ──────────────────────────────────────────────────────────


def parse_dwg_metadata(file_path: str | Path) -> dict[str, Any]:
    """Extract metadata from a DWG file.

    Attempts basic metadata via file header reading. Falls back to
    os.stat if libredwg is unavailable. Attempts libredwg if installed.

    Args:
        file_path: Path to .dwg or .dxf file.

    Returns:
        Dict with keys: file_path, file_size_mb, create_time, modify_time,
        dwg_version, autocad_release, is_dwg, libredwg_available.

    Raises:
        FileNotFoundError: If file does not exist.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"CAD file not found: {path}")

    stat = path.stat()
    result: dict[str, Any] = {
        "file_path": str(path),
        "file_size_mb": round(stat.st_size / (1024 * 1024), 2),
        "file_size_bytes": stat.st_size,
        "extension": path.suffix.lower(),
        "is_dwg": path.suffix.lower() == ".dwg",
        "create_time": _format_timestamp(stat.st_ctime),
        "modify_time": _format_timestamp(stat.st_mtime),
        "libredwg_available": False,
    }

    # Try to read DWG version from file header
    if path.suffix.lower() == ".dwg":
        try:
            with open(path, "rb") as f:
                header = f.read(128)
                version = _detect_dwg_version(header)
                if version:
                    result["dwg_version"] = version
                    result["autocad_release"] = DWG_VERSION_MAP.get(version, "Unknown")
                    result["magic_bytes"] = header[:6].hex(" ").upper()
                else:
                    result["dwg_version"] = "Unknown"
                    result["autocad_release"] = "Unknown"
                    result["magic_bytes"] = header[:6].hex(" ").upper()
        except Exception as exc:
            logger.warning("Failed to read DWG header: %s", exc)
            result["dwg_version"] = "Unreadable"
            result["autocad_release"] = "Unknown"

    # Try libredwg for deeper metadata
    if _check_libredwg():
        result["libredwg_available"] = True
        libredwg_meta = _parse_with_libredwg(path)
        if libredwg_meta:
            result.update(libredwg_meta)

    return result


def _detect_dwg_version(header: bytes) -> str | None:
    """Detect DWG version from the 6-byte header."""
    if len(header) < 6:
        return None
    # DWG files start with "AC" + version code
    try:
        tag = header[:6].decode("ascii", errors="ignore").strip("\x00").strip()
        # Match AC followed by digits
        match = re.match(r"AC\d{4}", tag)
        if match:
            return match.group()
    except Exception as _exc:
        pass
    return None


def _parse_with_libredwg(path: Path) -> dict[str, Any] | None:
    """Use libredwg's dwgread for rich metadata extraction."""
    try:
        result = subprocess.run(
            ["dwgread", "-v4", str(path)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode != 0:
            return None

        output = result.stdout + result.stderr

        # Extract known fields from dwgread output
        meta: dict[str, Any] = {}
        patterns: dict[str, str] = {
            "num_layers": r"num_layers[:\s]+(\d+)",
            "num_entities": r"num_entities[:\s]+(\d+)",
            "num_blocks": r"num_blocks[:\s]+(\d+)",
        }

        for key, pattern in patterns.items():
            m = re.search(pattern, output, re.IGNORECASE)
            if m:
                meta[key] = int(m.group(1))

        # Try to extract creation date from header variables
        date_patterns = [
            r"TDCREATE[:\s]+([\d.]+)",
            r"TDUPDATE[:\s]+([\d.]+)",
        ]
        for pat in date_patterns:
            m = re.search(pat, output, re.IGNORECASE)
            if m:
                try:
                    julian_date = float(m.group(1))
                    meta["dwg_create_date"] = _julian_to_date(julian_date)
                    break
                except (ValueError, OverflowError):
                    pass

        return meta if meta else None

    except (subprocess.TimeoutExpired, FileNotFoundError):
        return None


def _julian_to_date(julian: float) -> str:
    """Convert AutoCAD Julian date to ISO date string."""
    try:
        # AutoCAD Julian date epoch: December 30, 1899
        epoch = datetime(1899, 12, 30, tzinfo=UTC)
        dt = epoch + __import__("datetime").timedelta(days=julian)
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except Exception as _exc:
        return "N/A"


def _format_timestamp(ts: float) -> str:
    """Format Unix timestamp as human-readable ISO date string."""
    try:
        return datetime.fromtimestamp(ts, tz=UTC).strftime("%Y-%m-%d %H:%M:%S")
    except Exception as _exc:
        return "N/A"


def batch_parse_cad_files(
    directory: str | Path,
    recursive: bool = False,
) -> list[dict[str, Any]]:
    """Parse all DWG/DXF files in a directory.

    Args:
        directory: Directory to scan.
        recursive: Whether to recurse into subdirectories.

    Returns:
        List of metadata dicts, one per CAD file found.
    """
    dir_path = Path(directory)
    if not dir_path.is_dir():
        raise NotADirectoryError(f"Not a directory: {dir_path}")

    pattern = "**/*" if recursive else "*"
    cad_files: list[Path] = []
    for ext in SUPPORTED_EXTENSIONS:
        cad_files.extend(dir_path.glob(f"{pattern}{ext}"))

    results: list[dict[str, Any]] = []
    for cf in cad_files:
        try:
            results.append(parse_dwg_metadata(cf))
        except Exception as exc:
            logger.error("Failed to parse %s: %s", cf, exc)
            results.append(
                {
                    "file_path": str(cf),
                    "error": str(exc),
                }
            )

    return results


def check_capabilities() -> dict[str, bool]:
    """Return availability of CAD parsing dependencies."""
    return {
        "basic_metadata": True,  # Always available via os.stat
        "dwg_version_detection": True,  # File header reading
        "libredwg": _check_libredwg(),  # Rich metadata
    }


__all__ = [
    "batch_parse_cad_files",
    "cad_check_capabilities",
    "check_capabilities",
    "parse_dwg_metadata",
    "DWG_VERSION_MAP",
]

# Backward-compatible alias
cad_check_capabilities = check_capabilities
