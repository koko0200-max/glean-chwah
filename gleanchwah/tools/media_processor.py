"""Media content extraction — audio tracks, video frames, metadata.

Provides:
- extract_audio(): Extract audio track from video files.
- extract_frames(): Extract keyframes at interval.
- get_media_metadata(): Duration, resolution, codec info.

All optional: graceful degradation when ffmpeg/moviepy are not installed.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ── Optional dependency detection ───────────────────────────────────────

_HAS_MOVIEPY: bool = False
_HAS_FFMPEG: bool = False

try:
    import moviepy  # noqa: F401
    from moviepy import AudioFileClip, VideoFileClip  # noqa: F401

    _HAS_MOVIEPY = True
except ImportError:
    pass


def _check_ffmpeg() -> bool:
    """Check if ffmpeg is available on the system PATH."""
    global _HAS_FFMPEG
    if _HAS_FFMPEG:
        return True
    try:
        result = subprocess.run(
            ["ffmpeg", "-version"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        _HAS_FFMPEG = result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        _HAS_FFMPEG = False
    return _HAS_FFMPEG


def _require_ffmpeg() -> None:
    """Raise informative error if ffmpeg is not available."""
    if not _check_ffmpeg():
        raise RuntimeError(
            "ffmpeg is not installed or not on PATH. "
            "Install it from https://ffmpeg.org/download.html "
            "or via: winget install ffmpeg (Windows) / brew install ffmpeg (macOS) / "
            "apt install ffmpeg (Linux)."
        )


# ── Supported formats ───────────────────────────────────────────────────

VIDEO_EXTENSIONS: set[str] = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".flv", ".wmv", ".m4v"}
AUDIO_EXTENSIONS: set[str] = {".mp3", ".wav", ".aac", ".flac", ".ogg", ".m4a", ".wma", ".opus"}


# ── Public API ──────────────────────────────────────────────────────────


def get_media_metadata(file_path: str | Path) -> dict[str, Any]:
    """Extract media metadata using ffprobe.

    Args:
        file_path: Path to video or audio file.

    Returns:
        Dictionary with keys: duration_seconds, resolution, codec, bitrate,
        file_size_mb, frame_rate, audio_channels (where available).
        Returns limited info (file_size only) when ffprobe is unavailable.

    Raises:
        FileNotFoundError: If the file does not exist.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Media file not found: {path}")

    base_info: dict[str, Any] = {
        "file_path": str(path),
        "file_size_mb": round(path.stat().st_size / (1024 * 1024), 2),
        "extension": path.suffix.lower(),
    }

    # Try ffprobe
    ffp = _find_ffprobe()
    if ffp is None:
        base_info["_warning"] = (
            "ffprobe not available; only basic file metadata returned. "
            "Install ffmpeg for full metadata extraction."
        )
        return base_info

    try:
        result = subprocess.run(
            [
                ffp,
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode != 0:
            base_info["_warning"] = f"ffprobe failed: {result.stderr.strip()}"
            return base_info

        data = json.loads(result.stdout)

        fmt = data.get("format", {})
        base_info["duration_seconds"] = float(fmt.get("duration", 0))
        base_info["bitrate_bps"] = int(fmt.get("bit_rate", 0))
        base_info["format_name"] = fmt.get("format_name", "")

        streams = data.get("streams", [])
        for stream in streams:
            codec_type = stream.get("codec_type", "")
            if codec_type == "video":
                base_info["resolution"] = f"{stream.get('width', '?')}x{stream.get('height', '?')}"
                base_info["codec"] = stream.get("codec_name", "")
                fps_str = stream.get("r_frame_rate", "0/1")
                try:
                    num, den = fps_str.split("/")
                    base_info["frame_rate"] = round(float(num) / float(den), 2) if float(den) else 0
                except (ValueError, ZeroDivisionError):
                    base_info["frame_rate"] = 0
            elif codec_type == "audio":
                base_info["audio_codec"] = stream.get("codec_name", "")
                base_info["audio_channels"] = stream.get("channels", 0)
                base_info["audio_sample_rate"] = stream.get("sample_rate", "")

        return base_info

    except (subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        base_info["_warning"] = f"ffprobe error: {exc}"
        return base_info


def extract_audio(
    file_path: str | Path,
    output_path: str | Path | None = None,
    audio_format: str = "mp3",
    bitrate: str = "192k",
) -> str:
    """Extract audio track from a video file using ffmpeg.

    Args:
        file_path: Path to the video file.
        output_path: Optional output path. Auto-generated in temp dir if None.
        audio_format: Output audio format (mp3, wav, aac, etc.).
        bitrate: Audio bitrate (e.g., "192k", "128k").

    Returns:
        Absolute path to the extracted audio file.

    Raises:
        RuntimeError: If ffmpeg is not available.
        subprocess.CalledProcessError: If extraction fails.
    """
    _require_ffmpeg()
    path = Path(file_path)

    if output_path is None:
        temp_dir = Path(tempfile.gettempdir())
        output_path = temp_dir / f"{path.stem}_audio.{audio_format}"
    else:
        output_path = Path(output_path)

    cmd = [
        "ffmpeg",
        "-i",
        str(path),
        "-vn",  # no video
        "-acodec",
        "libmp3lame" if audio_format == "mp3" else audio_format,
        "-ab",
        bitrate,
        "-y",  # overwrite
        str(output_path),
    ]

    logger.info("Extracting audio: %s -> %s", path, output_path)
    subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=300)
    return str(output_path)


def extract_frames(
    file_path: str | Path,
    output_dir: str | Path | None = None,
    interval_seconds: float = 10.0,
    image_format: str = "jpg",
    quality: int = 2,
) -> list[str]:
    """Extract keyframes from a video at a regular interval.

    Args:
        file_path: Path to the video file.
        output_dir: Directory for extracted frames. Uses temp dir if None.
        interval_seconds: Extract one frame every N seconds.
        image_format: Output image format (jpg, png).
        quality: JPEG quality (2-31, lower = better). Ignored for PNG.

    Returns:
        List of absolute paths to extracted frame images.

    Raises:
        RuntimeError: If ffmpeg is not available.
    """
    _require_ffmpeg()
    path = Path(file_path)

    if output_dir is None:
        output_dir = Path(tempfile.gettempdir()) / f"{path.stem}_frames"
    else:
        output_dir = Path(output_dir)

    output_dir.mkdir(parents=True, exist_ok=True)

    output_pattern = output_dir / f"{path.stem}_%04d.{image_format}"

    cmd = [
        "ffmpeg",
        "-i",
        str(path),
        "-vf",
        f"fps=1/{interval_seconds}",
        "-q:v",
        str(quality),
        "-y",
        str(output_pattern),
    ]

    logger.info("Extracting frames from %s every %.1fs", path, interval_seconds)
    subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=600)

    # Gather output files
    frames = sorted(
        [str(p) for p in output_dir.glob(f"*.{image_format}")],
        key=os.path.getctime,
    )
    return frames


def is_video_file(file_path: str | Path) -> bool:
    """Check if the given file is a recognized video format."""
    return Path(file_path).suffix.lower() in VIDEO_EXTENSIONS


def is_audio_file(file_path: str | Path) -> bool:
    """Check if the given file is a recognized audio format."""
    return Path(file_path).suffix.lower() in AUDIO_EXTENSIONS


def _find_ffprobe() -> str | None:
    """Locate ffprobe on the system PATH."""
    try:
        subprocess.run(
            ["ffprobe", "-version"],
            capture_output=True,
            timeout=5,
        )
        return "ffprobe"
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None


# ── Module-level availability check ─────────────────────────────────────


def check_dependencies() -> dict[str, bool]:
    """Return availability status of optional media processing dependencies."""
    return {
        "ffmpeg": _check_ffmpeg(),
        "moviepy": _HAS_MOVIEPY,
    }


def get_capability_report() -> str:
    """Return a human-readable report of available media processing capabilities."""
    deps = check_dependencies()
    lines = ["Media Processing Capabilities:", "=" * 35]
    for dep, available in deps.items():
        status = "AVAILABLE" if available else "NOT AVAILABLE"
        lines.append(f"  {dep:<12} : {status}")
    lines.append("")

    caps: list[str] = []
    if deps["ffmpeg"]:
        caps.extend(["get_media_metadata()", "extract_audio()", "extract_frames()"])
    if deps["moviepy"]:
        caps.append("moviepy-based editing (trim/concat/effects)")
    if not caps:
        caps.append("No media processing available. Install ffmpeg and/or moviepy.")

    lines.append("Available Operations:")
    for cap in caps:
        lines.append(f"  - {cap}")
    return "\n".join(lines)


__all__ = [
    "check_dependencies",
    "extract_audio",
    "extract_frames",
    "get_capability_report",
    "get_media_metadata",
    "is_audio_file",
    "is_video_file",
    "media_check_capabilities",
]

# Backward-compatible alias
media_check_capabilities = check_dependencies
