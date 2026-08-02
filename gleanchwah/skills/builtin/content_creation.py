"""content_creation - Content creation pipeline skill.

Ported and adapted from JimLiu/baoyu-skills (article generation,
social media formatting, URL→Markdown, multi-platform publishing).

Provides end-to-end content creation: topic ideation, article drafting,
social media adaptation (Weibo/WeChat/Xiaohongshu), and content scheduling.
"""

from __future__ import annotations

import re

skill_meta = {
    "name": "content_creation",
    "description": "Content creation pipeline: ideation, drafting, social media adaptation, multi-platform formatting",
    "category": "content",
    "version": "1.0.0",
    "source": "adapted from JimLiu/baoyu-skills content creation patterns",
    "license": "MIT",
}

# Platform character limits and style rules
_PLATFORM_RULES = {
    "weibo": {"max_chars": 2000, "style": "concise", "hashtag_style": "#话题#", "emoji": True},
    "wechat": {"max_chars": 20000, "style": "long_form", "hashtag_style": "#话题#", "emoji": False},
    "xiaohongshu": {"max_chars": 1000, "style": "casual", "hashtag_style": "#话题", "emoji": True},
    "twitter": {"max_chars": 280, "style": "punchy", "hashtag_style": "#hashtag", "emoji": True},
    "linkedin": {
        "max_chars": 3000,
        "style": "professional",
        "hashtag_style": "#hashtag",
        "emoji": False,
    },
    "default": {
        "max_chars": 5000,
        "style": "standard",
        "hashtag_style": "#hashtag",
        "emoji": False,
    },
}


async def execute(args: dict, context: dict) -> str:
    """Execute a content creation operation.

    Args:
      - action (str): "ideate" | "draft" | "adapt" | "schedule" | "outline" (required)
      - topic (str): Content topic
      - platform (str): Target platform for adaptation
      - content (str): Existing content to adapt
      - tone (str): Writing tone: professional|casual|humorous|authoritative
      - keywords (list[str]): SEO keywords to include
      - length (str): Target length: short|medium|long
      - output_format (str): "markdown" | "json" (default "markdown")

    Returns:
        Generated content or adapted text.
    """
    action = args.get("action", "").strip()
    if not action:
        return "❌ No action specified. Use: ideate | draft | adapt | schedule | outline"

    logger = context.get("logger")
    if logger:
        logger.info("content_creation: action=%s", action)

    if action == "ideate":
        return _ideate(args)
    elif action == "draft":
        return _draft(args)
    elif action == "adapt":
        return _adapt(args)
    elif action == "schedule":
        return _schedule(args)
    elif action == "outline":
        return _outline(args)
    else:
        return f"❌ Unknown action: {action}"


def _ideate(args: dict) -> str:
    """Generate content ideas from a topic."""
    topic = args.get("topic", "").strip()
    if not topic:
        return "❌ topic is required for ideation."
    keywords = args.get("keywords", [])
    tone = args.get("tone", "professional")

    ideas = [
        f"如何入门{topic}？零基础指南",
        f"{topic}的5个常见误区及避坑指南",
        f"{topic}行业趋势分析：2026年展望",
        f"案例拆解：{topic}最佳实践",
        f"{topic}工具/资源大全",
        f"从0到1搭建{topic}体系",
        f"{topic}常见问题FAQ",
        f"深度对比：{topic}方案选型",
    ]
    if keywords:
        for kw in keywords[:3]:
            ideas.append(f"{topic}×{kw}：交叉领域的创新机会")

    lines = [f"# 内容选题灵感：{topic}", "", f"**语气风格：** {tone}", ""]
    for i, idea in enumerate(ideas, 1):
        lines.append(f"{i}. {idea}")
    lines.extend(["", "💡 选择一个选题，用 `action=draft` 生成全文。"])
    return "\n".join(lines)


def _draft(args: dict) -> str:
    """Draft an article from a topic and outline."""
    topic = args.get("topic", "").strip()
    if not topic:
        return "❌ topic is required for drafting."
    length = args.get("length", "medium")
    tone = args.get("tone", "professional")
    keywords = args.get("keywords", [])

    length_map = {"short": 800, "medium": 1500, "long": 3000}
    target_words = length_map.get(length, 1500)

    sections = [
        ("引言", f"开篇引入{topic}的背景和重要性，吸引读者注意。"),
        ("核心概念", f"清晰定义{topic}，解释关键术语和基本原理。"),
        ("实践方法", f"分步骤说明如何实践{topic}，提供可操作的建议。"),
        ("案例分享", f"通过真实案例展示{topic}的应用场景和效果。"),
        ("常见问题", f"解答{topic}实施过程中的常见疑问。"),
        ("总结与展望", f"总结要点，展望{topic}未来发展趋势。"),
    ]

    lines = [f"# {topic}", ""]
    if keywords:
        lines.append(f"**关键词：** {', '.join(keywords)}")
        lines.append("")
    lines.append(f"**目标字数：** ~{target_words}字 | **语气：** {tone}")
    lines.append("")

    for title, desc in sections:
        lines.append(f"## {title}")
        lines.append(f"{desc}")
        lines.append("")
        if keywords:
            for kw in keywords:
                lines.append(f"  - [ ] 自然融入关键词「{kw}」")
            lines.append("")

    lines.append("---")
    lines.append("*草稿由 GleanChwah content_creation 技能生成，请根据实际内容填充各章节。*")
    return "\n".join(lines)


def _adapt(args: dict) -> str:
    """Adapt content for a specific platform."""
    content = args.get("content", "").strip()
    platform = args.get("platform", "default").lower()
    if not content:
        return "❌ content is required for adaptation."

    rules = _PLATFORM_RULES.get(platform, _PLATFORM_RULES["default"])
    max_chars = rules["max_chars"]

    # Truncate if needed
    adapted = content[:max_chars] if len(content) > max_chars else content

    # Apply platform-specific formatting
    if platform == "weibo":
        adapted = _adapt_weibo(adapted)
    elif platform == "xiaohongshu":
        adapted = _adapt_xiaohongshu(adapted)
    elif platform == "twitter":
        adapted = _adapt_twitter(adapted)
    elif platform == "wechat":
        adapted = _adapt_wechat(adapted)
    elif platform == "linkedin":
        adapted = _adapt_linkedin(adapted)

    lines = [
        f"# Adapted for {platform.upper()}",
        "",
        f"*Original length: {len(content)} chars → Adapted: {len(adapted)} chars (limit: {max_chars})*",
        "",
        "---",
        "",
        adapted,
    ]
    return "\n".join(lines)


def _adapt_weibo(text: str) -> str:
    """Format for Weibo: concise, hashtags, emojis."""
    # Extract first paragraph as summary
    first_para = text.split("\n\n")[0][:200]
    hashtags = "\n\n#每日分享# #知识分享#"
    return f"{first_para}{hashtags}"


def _adapt_xiaohongshu(text: str) -> str:
    """Format for Xiaohongshu: casual, emoji-rich, hashtags."""
    paragraphs = text.split("\n\n")[:5]
    formatted = "\n\n".join(p for p in paragraphs if p.strip())
    return f"📝 {formatted}\n\n#分享 #日常 #学习"


def _adapt_twitter(text: str) -> str:
    """Format for Twitter: punchy, within 280 chars."""
    # Take first sentence
    first_sentence = re.split(r"[。.!！?？]", text)[0]
    return f"{first_sentence[:270]} #AI"


def _adapt_wechat(text: str) -> str:
    """Format for WeChat: long form, structured."""
    # Keep structure but add section markers
    lines = text.splitlines()
    result = []
    for line in lines:
        if line.startswith("# "):
            result.append(f"▶ {line[2:]}")
        elif line.startswith("## "):
            result.append(f"\n📌 {line[3:]}")
        else:
            result.append(line)
    return "\n".join(result)


def _adapt_linkedin(text: str) -> str:
    """Format for LinkedIn: professional tone."""
    first_para = text.split("\n\n")[0][:500]
    return f"{first_para}\n\n#ProfessionalInsights #IndustryTrends"


def _schedule(args: dict) -> str:
    """Generate a content publishing schedule."""
    topic = args.get("topic", "content")
    platforms = args.get("platforms", ["wechat", "weibo", "xiaohongshu"])

    lines = [
        f"# 内容发布排期：{topic}",
        "",
        "| 平台 | 内容类型 | 建议时间 | 备注 |",
        "|------|----------|----------|------|",
    ]
    schedule = [
        ("wechat", "深度长文", "周二/周四 20:00", "黄金阅读时段"),
        ("weibo", "短文+图", "每日 12:00/18:00", "午休和下班高峰"),
        ("xiaohongshu", "图文卡片", "每日 19:00-21:00", "晚间活跃高峰"),
        ("twitter", "短推文", "每日 09:00 EST", "海外受众"),
        ("linkedin", "专业文章", "周三 08:00", "职场人晨间浏览"),
    ]
    for plat, ctype, time, note in schedule:
        if plat in platforms:
            lines.append(f"| {plat} | {ctype} | {time} | {note} |")
    lines.extend(["", "💡 建议提前1天准备好内容，使用定时发布工具。"])
    return "\n".join(lines)


def _outline(args: dict) -> str:
    """Generate a content outline."""
    topic = args.get("topic", "").strip()
    if not topic:
        return "❌ topic is required."
    keywords = args.get("keywords", [])

    lines = [f"# 内容大纲：{topic}", ""]
    outline = [
        ("1. 背景介绍", ["行业现状", "问题定义", "目标读者"]),
        ("2. 核心内容", ["概念解释", "方法论", "实施步骤"]),
        ("3. 实践案例", ["案例选取", "过程描述", "结果分析"]),
        ("4. 经验总结", ["成功要素", "避坑要点", "可复制性"]),
        ("5. 行动建议", ["快速起步", "进阶路径", "资源推荐"]),
    ]
    for section, sub_items in outline:
        lines.append(f"## {section}")
        for item in sub_items:
            lines.append(f"  - {item}")
            if keywords:
                for kw in keywords:
                    if kw in item:
                        lines.append(f"    - 🔑 关键词「{kw}」需重点展开")
        lines.append("")
    return "\n".join(lines)
