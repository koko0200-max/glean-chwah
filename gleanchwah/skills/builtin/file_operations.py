"""file_operations - Read, write, delete, list, and find files in workspace."""

from __future__ import annotations

import glob as glob_module
import os
import shutil
from pathlib import Path
from typing import Any

skill_meta = {
    "name": "file_operations",
    "description": "Read, write, delete, list, and search files in workspace",
    "category": "system",
    "version": "1.0.0",
}


async def execute(args: dict, context: dict) -> str:
    """Perform file operations in the workspace.

    Actions:
      - read: Read file contents
      - write: Write content to a file (creates parent dirs)
      - delete: Delete a file or empty directory
      - list: List files in a directory
      - find: Search for files matching a pattern
      - copy: Copy a file or directory
      - move: Move/rename a file or directory
      - info: Get file/directory metadata

    Args:
      - path (str): Target file/directory path
      - content (str): Content to write (write action)
      - pattern (str): Glob pattern for find action (e.g. "**/*.py")
      - dest (str): Destination path (copy/move actions)
      - recursive (bool): List recursively (default False)
    """
    action = args.get("action", "list")
    path = args.get("path", "")
    logger = context.get("logger")

    if logger:
        logger.debug("file_operations: action=%s path=%s", action, path)

    try:
        if action == "read":
            return _read_file(path, logger)
        elif action == "write":
            return _write_file(path, args.get("content", ""), logger)
        elif action == "delete":
            return _delete_path(path, logger)
        elif action == "list":
            recursive = bool(args.get("recursive", False))
            return _list_directory(path, recursive, logger)
        elif action == "find":
            pattern = args.get("pattern", "**/*")
            return _find_files(path or ".", pattern, logger)
        elif action == "copy":
            dest = args.get("dest", "")
            return _copy_path(path, dest, logger)
        elif action == "move":
            dest = args.get("dest", "")
            return _move_path(path, dest, logger)
        elif action == "info":
            return _path_info(path, logger)
        else:
            return f"❌ Unknown action '{action}'"
    except Exception as e:
        return f"❌ file_operations error: {e}"


def _read_file(path: str, logger: Any) -> str:
    if not os.path.exists(path):
        return f"❌ File not found: {path}"

    try:
        with open(path, encoding="utf-8") as f:
            content = f.read()
        return content
    except UnicodeDecodeError:
        # Binary file
        file_size = os.path.getsize(path)
        return f"📄 Binary file ({file_size} bytes). Use 'info' for metadata."
    except Exception as e:
        return f"❌ Error reading {path}: {e}"


def _write_file(path: str, content: str, logger: Any) -> str:
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return f"✅ Wrote {len(content)} chars to {path}"
    except Exception as e:
        return f"❌ Error writing {path}: {e}"


def _delete_path(path: str, logger: Any) -> str:
    if not os.path.exists(path):
        return f"❌ Path not found: {path}"
    try:
        if os.path.isfile(path) or os.path.islink(path):
            os.remove(path)
            return f"✅ Deleted file: {path}"
        elif os.path.isdir(path):
            shutil.rmtree(path)
            return f"✅ Deleted directory: {path}"
        return f"❌ Path is neither file nor directory: {path}"
    except Exception as e:
        return f"❌ Error deleting {path}: {e}"


def _list_directory(path: str, recursive: bool, logger: Any) -> str:
    if not os.path.exists(path):
        return f"❌ Directory not found: {path}"
    if not os.path.isdir(path):
        return f"❌ Not a directory: {path}"

    try:
        entries = []
        if recursive:
            for root, dirs, files in os.walk(path):
                for name in dirs:
                    full = os.path.join(root, name)
                    entries.append(f"📁 {os.path.relpath(full, path)}/")
                for name in files:
                    full = os.path.join(root, name)
                    size = os.path.getsize(full)
                    entries.append(f"📄 {os.path.relpath(full, path)} ({_fmt_size(size)})")
        else:
            entries = sorted(os.listdir(path))
            detailed = []
            for name in entries:
                full = os.path.join(path, name)
                if os.path.isdir(full):
                    detailed.append(f"📁 {name}/")
                else:
                    size = os.path.getsize(full)
                    detailed.append(f"📄 {name} ({_fmt_size(size)})")
            entries = detailed

        total = len(entries)
        header = f"📂 {path} — {total} item(s)"
        return header + "\n" + "\n".join(entries[:500]) + ("\n..." if len(entries) > 500 else "")

    except Exception as e:
        return f"❌ Error listing {path}: {e}"


def _find_files(path: str, pattern: str, logger: Any) -> str:
    if not os.path.isdir(path):
        return f"❌ Directory not found: {path}"

    try:
        matches = sorted(glob_module.glob(os.path.join(path, pattern), recursive=True))
        # Filter to files only
        files = [m for m in matches if os.path.isfile(m)]
        if not files:
            return f"🔍 No files matching '{pattern}' in {path}"

        lines = [f"🔍 Found {len(files)} file(s) matching '{pattern}':", ""]
        for f in files:
            rel = os.path.relpath(f, path)
            size = _fmt_size(os.path.getsize(f))
            lines.append(f"  📄 {rel} ({size})")
        return "\n".join(lines[:102])
    except Exception as e:
        return f"❌ Error finding files: {e}"


def _copy_path(src: str, dest: str, logger: Any) -> str:
    if not os.path.exists(src):
        return f"❌ Source not found: {src}"
    try:
        if os.path.isdir(src):
            shutil.copytree(src, dest)
            return f"✅ Copied directory {src} → {dest}"
        else:
            Path(dest).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            return f"✅ Copied file {src} → {dest}"
    except Exception as e:
        return f"❌ Copy error: {e}"


def _move_path(src: str, dest: str, logger: Any) -> str:
    if not os.path.exists(src):
        return f"❌ Source not found: {src}"
    try:
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        shutil.move(src, dest)
        return f"✅ Moved {src} → {dest}"
    except Exception as e:
        return f"❌ Move error: {e}"


def _path_info(path: str, logger: Any) -> str:
    if not os.path.exists(path):
        return f"❌ Path not found: {path}"

    stat = os.stat(path)
    is_dir = os.path.isdir(path)
    info = [
        f"📄 Path: {os.path.abspath(path)}",
        f"   Type: {'Directory' if is_dir else 'File'}",
        f"   Size: {_fmt_size(stat.st_size)}",
        f"   Modified: {_fmt_time(stat.st_mtime)}",
        f"   Created: {_fmt_time(stat.st_ctime)}",
        f"   Permissions: {oct(stat.st_mode)[-3:]}",
    ]
    if not is_dir:
        info.append(f"   Extension: {Path(path).suffix}")
    return "\n".join(info)


def _fmt_size(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} PB"


def _fmt_time(ts: float) -> str:
    import datetime

    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
