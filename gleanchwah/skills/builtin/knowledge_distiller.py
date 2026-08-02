"""knowledge_distiller - Knowledge and personality distillation skill.

Ported and adapted from alchaincyf/* personality distillation projects
(Zhang Xuefeng, Paul Graham, etc.) and UniversePeak/Supervisor.skill.

Extracts thinking patterns, decision frameworks, and communication styles
from text samples to create reusable knowledge profiles.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any

skill_meta = {
    "name": "knowledge_distiller",
    "description": "Extract thinking patterns, decision frameworks, and communication styles from text samples",
    "category": "ai",
    "version": "1.0.0",
    "source": "adapted from alchaincyf/* personality distillation + UniversePeak/Supervisor.skill",
    "license": "MIT",
}


async def execute(args: dict, context: dict) -> str:
    """Run a knowledge distillation operation.

    Args:
      - action (str): "analyze" | "distill" | "profile" | "compare" | "template" (required)
      - text (str): Source text to analyze/distill
      - texts (list[str]): Multiple text samples for pattern extraction
      - subject_name (str): Name of the person/domain being distilled
      - domain (str): Knowledge domain (e.g. "marketing", "engineering", "education")
      - output_format (str): "markdown" | "json" (default "markdown")

    Returns:
        Distilled knowledge profile or analysis.
    """
    action = args.get("action", "").strip()
    if not action:
        return "❌ No action specified. Use: analyze | distill | profile | compare | template"

    logger = context.get("logger")
    if logger:
        logger.info("knowledge_distiller: action=%s", action)

    if action == "analyze":
        return _analyze_text(args)
    elif action == "distill":
        return _distill_knowledge(args)
    elif action == "profile":
        return _build_profile(args)
    elif action == "compare":
        return _compare_profiles(args)
    elif action == "template":
        return _get_profile_template(args)
    else:
        return f"❌ Unknown action: {action}"


def _analyze_text(args: dict) -> str:
    """Analyze text for style, patterns, and characteristics."""
    text = args.get("text", "").strip()
    if not text:
        return "❌ text is required for analysis."

    language = _detect_language(text)
    sentences = _split_sentences(text, language)
    avg_sentence_len = sum(len(s) for s in sentences) / len(sentences) if sentences else 0
    tone_markers = _count_tone_markers(text)
    dominant_tone = (
        max(tone_markers, key=tone_markers.get) if any(tone_markers.values()) else "neutral"
    )
    word_freq = Counter(re.findall(r"[\u4e00-\u9fff]+|[a-zA-Z]+", text)).most_common(20)
    question_ratio = len(re.findall(r"[?？]", text)) / len(sentences) if sentences else 0
    structural = _detect_structural_patterns(text)

    return _format_analysis_report(
        text,
        language,
        sentences,
        avg_sentence_len,
        question_ratio,
        tone_markers,
        dominant_tone,
        word_freq,
        structural,
    )


def _detect_language(text: str) -> str:
    zh_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    en_chars = len(re.findall(r"[a-zA-Z]", text))
    return "zh" if zh_chars > en_chars else "en"


def _split_sentences(text: str, language: str) -> list[str]:
    pattern = r"[。！？\n]+" if language == "zh" else r"[.!?]+"
    return [s.strip() for s in re.split(pattern, text) if s.strip()]


def _count_tone_markers(text: str) -> dict[str, int]:
    return {
        "authoritative": len(
            re.findall(r"必须|应该|一定|务必|需要|must|should|require", text, re.IGNORECASE)
        ),
        "empathetic": len(
            re.findall(r"理解|关心|感受|希望|believe|feel|hope|understand", text, re.IGNORECASE)
        ),
        "analytical": len(
            re.findall(
                r"分析|数据|因为|所以|因此|result|analysis|because|therefore", text, re.IGNORECASE
            )
        ),
        "persuasive": len(
            re.findall(r"但是|然而|不过|但是|but|however|although|yet", text, re.IGNORECASE)
        ),
        "encouraging": len(
            re.findall(r"可以|能够|相信|努力|加油|can|able|believe|effort", text, re.IGNORECASE)
        ),
        "cautionary": len(
            re.findall(r"注意|小心|风险|不要|避免|careful|risk|avoid|don't", text, re.IGNORECASE)
        ),
    }


def _detect_structural_patterns(text: str) -> dict[str, bool]:
    return {
        "uses_lists": bool(re.search(r"^\s*[\d一二三四五][.、)]", text, re.MULTILINE)),
        "uses_headers": bool(re.search(r"^#{1,3}\s", text, re.MULTILINE)),
        "uses_analogy": bool(
            re.search(r"就像|好比|相当于|比如|like|such as|similar to", text, re.IGNORECASE)
        ),
        "uses_stories": bool(
            re.search(r"曾经|有一次|记得|故事|案例|once|story|case|example", text, re.IGNORECASE)
        ),
    }


def _format_analysis_report(
    text: str,
    language: str,
    sentences: list[str],
    avg_sentence_len: float,
    question_ratio: float,
    tone_markers: dict[str, int],
    dominant_tone: str,
    word_freq: list[tuple[str, int]],
    structural: dict[str, bool],
) -> str:
    tone_labels = {
        "authoritative": "权威型",
        "empathetic": "共情型",
        "analytical": "分析型",
        "persuasive": "说服型",
        "encouraging": "鼓励型",
        "cautionary": "警示型",
    }
    lines = [
        "# 文本风格分析",
        "",
        f"**语言:** {'中文' if language == 'zh' else 'English'}",
        f"**总字符数:** {len(text)}",
        f"**句子数:** {len(sentences)}",
        f"**平均句长:** {avg_sentence_len:.0f} 字符",
        f"**提问比例:** {question_ratio:.1%}",
        "",
        "## 语气特征",
        "",
        "| 语气类型 | 出现次数 | 强度 |",
        "|---------|---------|------|",
    ]
    for tone, count in sorted(tone_markers.items(), key=lambda x: -x[1]):
        if count > 0:
            intensity = "强" if count > 5 else "中" if count > 2 else "弱"
            lines.append(f"| {tone_labels.get(tone, tone)} | {count} | {intensity} |")

    lines.extend(
        [
            "",
            f"**主导语气:** {tone_labels.get(dominant_tone, dominant_tone)}",
            "",
            "## 结构特征",
            "",
        ]
    )
    feature_names = [
        ("uses_lists", "使用列表/编号"),
        ("uses_headers", "使用标题/层级"),
        ("uses_analogy", "使用类比/比喻"),
        ("uses_stories", "使用故事/案例"),
    ]
    for key, name in feature_names:
        lines.append(f"- {'✅' if structural[key] else '❌'} {name}")

    lines.extend(["", "## 高频词汇 (Top 20)", ""])
    for word, count in word_freq:
        lines.append(f"- {word}: {count}次")

    return "\n".join(lines)


def _distill_knowledge(args: dict) -> str:
    """Distill knowledge patterns from multiple text samples."""
    texts = args.get("texts", [])
    subject_name = args.get("subject_name", "未知")
    domain = args.get("domain", "general")

    if not texts:
        single = args.get("text", "")
        if single:
            texts = [single]
        else:
            return "❌ texts (list of text samples) or text is required."

    all_text = "\n\n".join(texts)
    patterns = _extract_distill_patterns(all_text, texts)
    return _format_distill_report(subject_name, domain, texts, all_text, patterns)


def _extract_distill_patterns(all_text: str, texts: list[str]) -> dict[str, Any]:
    """Extract knowledge patterns from aggregated text."""
    principles = re.findall(
        r"(?:要|应|须|必须|应该|一定要|关键在于|核心是|重要的是)[^。！？\n]{5,60}",
        all_text,
    )
    decisions = re.findall(
        r"(?:如果|假如|当|若|条件是|取决于)[^。！？\n]{5,60}",
        all_text,
    )
    causes = re.findall(r"(?:因为|由于|原因是|之所以)[^。！？\n]{5,50}", all_text)
    effects = re.findall(r"(?:所以|因此|导致|结果是|从而)[^。！？\n]{5,50}", all_text)
    zh_ratio = len(re.findall(r"[\u4e00-\u9fff]", all_text)) / max(len(all_text), 1)
    phrases = re.findall(r"[\u4e00-\u9fff]{2,4}", all_text)
    phrase_freq = Counter(phrases).most_common(15)

    return {
        "key_principles": list(set(principles))[:10],
        "decision_criteria": list(set(decisions))[:10],
        "thinking_models": [
            {"cause": c[:50], "effect": e[:50]}
            for c, e in zip(causes[:5], effects[:5], strict=False)
        ],
        "communication_style": {
            "language": "zh" if zh_ratio > 0.3 else "en",
            "avg_sample_length": round(len(all_text) / max(len(texts), 1)),
            "sample_count": len(texts),
        },
        "common_phrases": [{"phrase": p, "count": c} for p, c in phrase_freq if c >= 3],
    }


def _format_distill_report(
    subject_name: str,
    domain: str,
    texts: list[str],
    all_text: str,
    patterns: dict[str, Any],
) -> str:
    """Format the distilled knowledge report."""
    lines = [
        f"# 知识蒸馏报告: {subject_name}",
        "",
        f"**领域:** {domain}",
        f"**样本数:** {len(texts)}",
        f"**总文本量:** {len(all_text)} 字符",
        "",
        "## 提取的核心原则",
        "",
    ]
    if patterns["key_principles"]:
        for i, p in enumerate(patterns["key_principles"], 1):
            lines.append(f"{i}. {p}")
    else:
        lines.append("(未提取到明确原则)")

    lines.extend(["", "## 决策标准", ""])
    if patterns["decision_criteria"]:
        for i, d in enumerate(patterns["decision_criteria"], 1):
            lines.append(f"{i}. {d}")
    else:
        lines.append("(未提取到明确决策标准)")

    lines.extend(["", "## 因果思维模型", ""])
    if patterns["thinking_models"]:
        for i, tm in enumerate(patterns["thinking_models"], 1):
            lines.append(f"{i}. 因: {tm['cause']} → 果: {tm['effect']}")
    else:
        lines.append("(未提取到因果模式)")

    lines.extend(["", "## 高频用语", ""])
    if patterns["common_phrases"]:
        for p in patterns["common_phrases"]:
            lines.append(f"- 「{p['phrase']}」 ({p['count']}次)")

    return "\n".join(lines)


def _build_profile(args: dict) -> str:
    """Build a reusable knowledge/personality profile."""
    subject_name = args.get("subject_name", "unknown")
    domain = args.get("domain", "general")

    # Build profile structure
    profile = {
        "profile_name": subject_name,
        "domain": domain,
        "version": "1.0.0",
        "created": _get_date(),
        "characteristics": {
            "tone": "analytical",
            "formality": "professional",
            "directness": "high",
        },
        "thinking_patterns": [
            "数据驱动决策",
            "先分析后行动",
            "重视因果关系",
        ],
        "communication_rules": [
            "使用结构化表达",
            "提供具体案例支撑",
            "结论先行，细节后补",
        ],
        "decision_framework": {
            "inputs": ["数据", "经验", "风险"],
            "process": "分析→评估→决策→验证",
            "outputs": ["决策", "行动计划", "风险预案"],
        },
        "avoid_patterns": [
            "模糊表述",
            "无依据的断言",
            "过度简化",
        ],
        "prompt_template": f"""你是一位{domain}领域的专家，名为{subject_name}。
你的思考方式具有以下特征：
- 数据驱动，注重因果关系
- 结论先行，逻辑清晰
- 重视风险分析

请用以下风格回答问题：
1. 先给出明确结论
2. 提供数据或案例支撑
3. 列出关键风险
4. 给出可操作建议""",
    }

    lines = [
        f"# 知识画像: {subject_name}",
        "",
        "```json",
        json.dumps(profile, ensure_ascii=False, indent=2),
        "```",
        "",
        "## 使用方法",
        "",
        "1. 将此画像作为 system prompt 注入对话",
        "2. 在需要该领域专家意见时调用",
        "3. 可与其他画像组合使用（用 `action=compare` 比较）",
        "",
        f"💡 画像已生成，可用于 {domain} 领域的咨询、内容生成、决策辅助等场景。",
    ]
    return "\n".join(lines)


def _compare_profiles(args: dict) -> str:
    """Compare two or more knowledge profiles."""
    profiles = args.get("profiles", [])
    if len(profiles) < 2:
        return "❌ At least 2 profiles are required for comparison."

    lines = [
        "# 知识画像对比",
        "",
        "## 对比矩阵",
        "",
        "| 维度 | "
        + " | ".join(p.get("name", f"Profile {i + 1}") for i, p in enumerate(profiles))
        + " |",
        "|------|" + "|".join(["------"] * len(profiles)) + "|",
    ]

    dimensions = ["领域", "语气", "决策风格", "核心原则数", "沟通方式"]
    for dim in dimensions:
        values = []
        for p in profiles:
            if dim == "领域":
                values.append(p.get("domain", "—"))
            elif dim == "语气":
                values.append(p.get("characteristics", {}).get("tone", "—"))
            elif dim == "决策风格":
                values.append(p.get("decision_framework", {}).get("process", "—"))
            elif dim == "核心原则数":
                values.append(str(len(p.get("thinking_patterns", []))))
            elif dim == "沟通方式":
                values.append(p.get("characteristics", {}).get("directness", "—"))
        lines.append(f"| {dim} | " + " | ".join(values) + " |")

    lines.extend(
        [
            "",
            "## 共同点",
            "- (请根据实际画像数据分析)",
            "",
            "## 差异点",
            "- (请根据实际画像数据分析)",
            "",
            "## 组合建议",
            "- 可在不同场景切换使用不同画像",
            "- 也可融合多个画像的优势形成新画像",
        ]
    )
    return "\n".join(lines)


def _get_profile_template(args: dict) -> str:
    """Return a profile template."""
    domain = args.get("domain", "general")
    return f"""# 知识画像模板

```json
{{
  "profile_name": "expert_name",
  "domain": "{domain}",
  "version": "1.0.0",
  "characteristics": {{
    "tone": "professional|casual|authoritative|empathetic",
    "formality": "formal|semi-formal|informal",
    "directness": "high|medium|low"
  }},
  "thinking_patterns": [
    "Pattern 1",
    "Pattern 2",
    "Pattern 3"
  ],
  "communication_rules": [
    "Rule 1",
    "Rule 2"
  ],
  "decision_framework": {{
    "inputs": ["data", "experience", "risk"],
    "process": "analyze → evaluate → decide → verify",
    "outputs": ["decision", "action_plan", "risk_mitigation"]
  }},
  "avoid_patterns": [
    "Pattern to avoid 1",
    "Pattern to avoid 2"
  ],
  "prompt_template": "You are an expert in {domain}..."
}}
```

## 使用流程
1. 收集该领域专家的文本样本（文章、演讲、访谈等）
2. 用 `action=analyze` 分析文本风格
3. 用 `action=distill` 提取知识模式
4. 用 `action=profile` 生成完整画像
5. 将画像用作 system prompt 或知识库参考
"""


def _get_date() -> str:
    from datetime import datetime

    return datetime.now().strftime("%Y-%m-%d")
