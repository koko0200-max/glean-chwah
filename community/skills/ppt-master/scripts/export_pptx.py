"""ppt-master 脚本层：把 SVG 渲染结果导出为 PPTX。

这是三层规范的「第二层·可执行脚本」示范——技能不只是描述怎么做，而是能直接干活。
依赖 ``gleanchwah.engine.ppt_export.PPTXExporter``；若包未安装则给出友好提示。

用法::

    python export_pptx.py slide.svg --out deck.pptx
    python export_pptx.py slide.svg --out deck.pptx --title "季度汇报"
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# 让脚本在仓库内直接运行时也能找到 gleanchwah 包：向上找到含 gleanchwah/ 的目录
_REPO_ROOT = next(
    (p for p in Path(__file__).resolve().parents if (p / "gleanchwah").is_dir()),
    None,
)
if _REPO_ROOT is not None and str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


def main() -> int:
    ap = argparse.ArgumentParser(description="把 SVG 导出为可编辑 PPTX")
    ap.add_argument("svg", help="输入 SVG 文件路径")
    ap.add_argument("--out", default="deck.pptx", help="输出 PPTX 路径")
    ap.add_argument("--title", default="", help="可选标题，写入首页")
    args = ap.parse_args()

    svg = Path(args.svg)
    if not svg.exists():
        print(f"[ppt-master] 输入文件不存在: {svg}")
        return 2

    try:
        from gleanchwah.engine.ppt_export import PPTXExporter
    except Exception as exc:  # 包未安装时的友好降级
        print(f"[ppt-master] 无法导入 gleanchwah.engine.ppt_export: {exc}")
        print("             请先安装 gleanchwah 后再使用本脚本。")
        return 2

    exporter = PPTXExporter()
    exporter.create_presentation(title=args.title or "GleanChwah Report")
    if args.title:
        exporter.add_title_slide(args.title)
    exporter.add_chart_slide(title=args.title or svg.stem, svg_path=str(svg))
    out = exporter.save(args.out)
    print(f"[ppt-master] 已导出: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
