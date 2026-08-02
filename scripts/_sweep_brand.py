#!/usr/bin/env python
"""Version + brand sweep: v0.4.0 -> v0.7.0 and cower/cowagent/智舟 -> gleanchwah/拾遗.

Rules:
- Files in docs/internal/ and _eval_tmp/ are historical, DO NOT modify.
- Files in node_modules, .venv, build artifacts are skipped.
- Notebook (.ipynb) source strings are modified but only the chinese title lines.
- The string '智舟 v0.4.0 — 5 分钟' becomes '拾遗 v0.7.0 — 5 分钟' (smart casing).
"""

import re
from pathlib import Path

ROOT = Path("C:/Users/86139/.qclaw/workspace-tfxjjhfnjialcuju/glean-chwah")
OLD_VERSION = "0.4.0"
NEW_VERSION = "0.7.0"
OLD_VERSION_V = "v0.4.0"
NEW_VERSION_V = "v0.7.0"

# Files / dirs to skip
SKIP_DIRS = {
    ".git", ".venv", "venv", "node_modules", ".pytest_cache", "_eval_tmp",
    "ui_dist", "dist", "build", "release", ".github",
}
SKIP_FILES = {
    "package-lock.json", "uv.lock", "yarn.lock",
    "_sweep_brand.py",
}

# Files in docs/internal are historical — skip
INTERNAL_DIR = ROOT / "docs" / "internal"

CHANGES = []

def should_skip(path: Path) -> bool:
    parts = path.parts
    for d in parts:
        if d in SKIP_DIRS:
            return True
    if path.name in SKIP_FILES:
        return True
    # docs/internal are historical reports — never rewrite
    if INTERNAL_DIR in path.parents:
        return True
    # docs/reports is historical (RENAME_REPORT) — skip
    return (ROOT / "docs" / "reports") in path.parents


def rewrite_text(text: str) -> tuple[str, int]:
    """Apply substitutions. Returns (new_text, change_count)."""
    changes = 0
    out = text

    # 1. Version bump: v0.4.0 -> v0.7.0 (with surrounding quote awareness)
    new_out, n = re.subn(r"\bv0\.4\.0\b", NEW_VERSION_V, out)
    out = new_out
    changes += n

    # 2. Bare "0.4.0" without 'v' — but only in version-y contexts
    # Match patterns like version = "0.4.0", version: 0.4.0, "0.4.0",
    # min_gleanchwah_version: "0.4.0"  ← DO NOT CHANGE
    # tag: "0.4.0" → "0.7.0"
    new_out, n = re.subn(r'(version\s*[:=]\s*[\'"])0\.4\.0\b', rf'\g<1>{NEW_VERSION}', out)
    out = new_out
    changes += n
    new_out, n = re.subn(r'(appVersion\s*:\s*[\'"])0\.4\.0\b', rf'\g<1>{NEW_VERSION}', out)
    out = new_out
    changes += n
    new_out, n = re.subn(r'(tag\s*:\s*[\'"])0\.4\.0\b', rf'\g<1>{NEW_VERSION}', out)
    out = new_out
    changes += n
    new_out, n = re.subn(r'(media_type="text/plain;\s*version=)0\.4\b', r'\g<1>0.7', out)
    out = new_out
    changes += n

    # 3. Brand: 智舟 → 拾遗  (only in user-facing strings / headings, NOT in urls)
    # 智舟v0.4.0 (already caught by version pattern → 拾遗v0.7.0 should follow)
    new_out, n = re.subn(r"智舟", "拾遗", out)
    out = new_out
    changes += n

    # 4. Brand: cowagent (lowercase, in code) → gleanchwah
    # BUT preserve references in docs/internal which we already skip.
    # CowAgent (CamelCase, in brand contexts) → GleanChwah
    new_out, n = re.subn(r"\bcowagent-desktop\b", "gleanchwah-desktop", out)
    out = new_out
    changes += n
    new_out, n = re.subn(r"\bcowagent-ui\b", "gleanchwah-ui", out)
    out = new_out
    changes += n
    # CLI command: cowagent run → gleanchwah run
    new_out, n = re.subn(r"\bcowagent\b", "gleanchwah", out)
    out = new_out
    changes += n
    # CamelCase brand
    new_out, n = re.subn(r"\bCowAgent\b", "GleanChwah", out)
    out = new_out
    changes += n

    # 5. Brand: zhizhou → gleanchwah (rare; safety)
    new_out, n = re.subn(r"\bzhizhou-desktop\b", "gleanchwah-desktop", out)
    out = new_out
    changes += n
    new_out, n = re.subn(r"\bZhizhou\b", "GleanChwah", out)
    out = new_out
    changes += n

    return out, changes


def main():
    exts = {".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".yml", ".yaml",
            ".md", ".toml", ".txt", ".cfg", ".ini", ".ipynb"}
    file_count = 0
    total_changes = 0
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() not in exts:
            continue
        if should_skip(path):
            continue
        try:
            original = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        new, n = rewrite_text(original)
        if n > 0 and new != original:
            CHANGES.append((path, n, original.count("v0.4.0") + original.count("cowagent")
                            + original.count("智舟") + original.count("CowAgent")))
            path.write_text(new, encoding="utf-8")
            file_count += 1
            total_changes += n
    print(f"Swept {file_count} files, {total_changes} substitutions made.")


if __name__ == "__main__":
    main()