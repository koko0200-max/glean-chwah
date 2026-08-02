"""compress_tool - ZIP/TAR/GZ compression tools"""

skill_meta = {
    "name": "compress_tool",
    "description": "Create and extract ZIP/TAR/GZ archives",
    "category": "system",
    "version": "1.0.0",
}

import os  # noqa: E402
import tarfile  # noqa: E402
import zipfile  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Literal  # noqa: E402


def _safe_extract_zip(zf: zipfile.ZipFile, dest: str | os.PathLike) -> None:
    """Extract a zip archive, rejecting any member escaping ``dest`` (zip-slip).

    ``zipfile`` has no ``filter=`` argument, so member paths are validated
    explicitly before extraction.
    """
    dest_resolved = Path(dest).resolve()
    for member in zf.namelist():
        target = (dest_resolved / member).resolve()
        if target != dest_resolved and not str(target).startswith(str(dest_resolved) + os.sep):
            raise RuntimeError(f"Unsafe zip member (path traversal): {member!r}")
    zf.extractall(str(dest_resolved))  # nosec B202 (validated above)


async def execute(args: dict, context: dict) -> str:
    action = args.get("action", "compress")
    sources = args.get("sources", [])
    output = args.get("output", "archive.zip")
    fmt = args.get("format", "zip")
    if not isinstance(sources, list):
        sources = [sources]
    if not sources:
        return "Error: 'sources' required"
    try:
        handler = _COMPRESS_ACTIONS.get(action)
        if handler is None:
            return f"Unknown action: {action}"
        return handler(args, sources, output, fmt)
    except Exception as e:
        return f"Compress error: {e}"


def _do_compress(args: dict, sources: list, output: str, fmt: str) -> str:
    if fmt == "zip":
        _compress_zip(sources, output)
    elif fmt in ("tar", "tar.gz", "tgz"):
        _compress_tar(sources, output, fmt)
    else:
        return f"Unsupported format: {fmt}"
    return f"✅ Created {output} ({os.path.getsize(output)} bytes)"


def _compress_zip(sources: list, output: str) -> None:
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as zf:
        for src in sources:
            if os.path.isfile(src):
                zf.write(src, os.path.basename(src))
            elif os.path.isdir(src):
                for root, dirs, files in os.walk(src):  # noqa: B007
                    for f in files:
                        zf.write(os.path.join(root, f))


def _compress_tar(sources: list, output: str, fmt: str) -> None:
    mode: Literal["w", "w:gz"] = "w:gz" if fmt in ("tar.gz", "tgz") else "w"
    with tarfile.open(output, mode) as tf:
        for src in sources:
            tf.add(src, arcname=os.path.basename(src))


def _do_extract(args: dict, sources: list, output: str, fmt: str) -> str:
    dst = args.get("destination", ".")
    if output.endswith(".zip"):
        with zipfile.ZipFile(output, "r") as zf:
            _safe_extract_zip(zf, dst)
    else:
        with tarfile.open(output, "r:*") as tf:
            tf.extractall(dst, filter="data")  # nosec B202
    return f"✅ Extracted {output} → {dst}"


_COMPRESS_ACTIONS = {
    "compress": _do_compress,
    "extract": _do_extract,
}
