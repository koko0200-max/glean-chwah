"""
Component Extractor — 从参考项目中提取组件并适配到 GleanChwah。

Usage:
    python tools/extract_component.py \
        --source /tmp/zettlr-ref \
        --files src/common/vue/Sidebar.vue:ui/src/components/layout/SidePanel.vue \
                src/common/vue/context-menu.ts:ui/src/composables/useContextMenu.ts \
        --license MIT \
        --author "Zettlr Team"

流程：
    1. 复制源文件到目标路径
    2. 在文件头部插入 THIRD_PARTY 许可证声明
    3. 自动替换常见 import 路径（可配置映射规则）
    4. 生成提取记录到 THIRD_PARTY_NOTICES.md
"""
from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

# ── Import 路径映射规则 ──────────────────────────────────────────────────────
# key = 源项目中的路径前缀, value = GleanChwah 中的对应路径
DEFAULT_PATH_MAP = {
    # Zettlr
    "@/common/store": "@/stores",
    "@/common/vue": "@/components",
    "@/common/util": "@/utils",
    "@/common/modules": "@/modules",
    # Antares SQL
    "@/stores/": "@/stores/",
    "@/components/": "@/components/",
    # 通用
    "@/renderer/": "@/",
    "@/main/": "@/main/",
}

LICENSE_HEADERS = {
    "MIT": """/**
 * This file is derived from {project} (https://github.com/{repo})
 * Copyright (c) {author}
 * Licensed under the MIT License.
 * 
 * Original source: {source_file}
 * Extracted: {date}
 */
""",
    "Apache-2.0": """/**
 * This file is derived from {project} (https://github.com/{repo})
 * Copyright (c) {author}
 * Licensed under the Apache License, Version 2.0.
 * 
 * Original source: {source_file}
 * Extracted: {date}
 */
""",
}


def extract_component(
    source_dir: Path,
    file_mapping: list[tuple[str, str]],
    project: str,
    repo: str,
    author: str,
    license_type: str,
    path_map: dict[str, str] | None = None,
) -> None:
    """Extract files from source project and adapt for GleanChwah."""
    path_map = path_map or DEFAULT_PATH_MAP
    header_template = LICENSE_HEADERS.get(license_type, LICENSE_HEADERS["MIT"])
    extracted: list[dict] = []

    for src_rel, dst_rel in file_mapping:
        src_path = source_dir / src_rel
        dst_path = Path(dst_rel)

        if not src_path.exists():
            print(f"  SKIP: {src_rel} not found")
            continue

        # Read source
        content = src_path.read_text(encoding="utf-8")

        # Add license header
        header = header_template.format(
            project=project,
            repo=repo,
            author=author,
            source_file=src_rel,
            date=date.today().isoformat(),
        )
        content = header + "\n" + content

        # Apply path mappings
        for old_prefix, new_prefix in path_map.items():
            content = content.replace(old_prefix, new_prefix)

        # Write to destination
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        dst_path.write_text(content, encoding="utf-8")

        print(f"  OK: {src_rel} → {dst_rel}")
        extracted.append({
            "source": src_rel,
            "destination": dst_rel,
            "license": license_type,
            "project": project,
            "repo": repo,
        })

    # Update THIRD_PARTY_NOTICES.md
    if extracted:
        _update_notices(extracted)

    print(f"\nExtracted {len(extracted)} file(s).")


def _update_notices(extracted: list[dict]) -> None:
    """Append extraction records to THIRD_PARTY_NOTICES.md."""
    notices_path = Path("THIRD_PARTY_NOTICES.md")
    existing = notices_path.read_text(encoding="utf-8") if notices_path.exists() else ""

    new_entries = []
    for item in extracted:
        entry = (
            f"\n## {item['project']}\n\n"
            f"- **Source**: {item['source']}\n"
            f"- **Destination**: {item['destination']}\n"
            f"- **License**: {item['license']}\n"
            f"- **Repository**: https://github.com/{item['repo']}\n"
        )
        if item["destination"] not in existing:
            new_entries.append(entry)

    if new_entries:
        if not existing:
            existing = "# Third Party Notices\n\nThis file lists open-source components extracted into this project."
        existing += "\n" + "".join(new_entries)
        notices_path.write_text(existing, encoding="utf-8")
        print(f"  Updated: {notices_path}")


def parse_file_mapping(mapping_str: str) -> list[tuple[str, str]]:
    """Parse 'src:dst,src:dst' format."""
    pairs = []
    for item in mapping_str.split(","):
        if ":" in item:
            src, dst = item.strip().split(":", 1)
            pairs.append((src.strip(), dst.strip()))
    return pairs


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Extract components from reference projects")
    ap.add_argument("--source", required=True, help="Source project directory")
    ap.add_argument("--files", required=True, help="File mapping: src1:dst1,src2:dst2")
    ap.add_argument("--project", required=True, help="Source project name")
    ap.add_argument("--repo", required=True, help="GitHub repo (owner/repo)")
    ap.add_argument("--author", required=True, help="Original author/copyright holder")
    ap.add_argument("--license", default="MIT", choices=["MIT", "Apache-2.0"])
    ns = ap.parse_args()

    extract_component(
        source_dir=Path(ns.source),
        file_mapping=parse_file_mapping(ns.files),
        project=ns.project,
        repo=ns.repo,
        author=ns.author,
        license_type=ns.license,
    )
