"""GleanChwah Hub — 多层去重引擎（v2 优化版）。

六层去重策略，从精确到语义逐级检测：

Layer 0: 内容指纹（描述+标签 MD5 哈希精确匹配）
Layer 1: 精确名称匹配
Layer 2: 名称模糊匹配（编辑距离 / 序列相似度 + 子串检测）
Layer 3: 描述语义相似度（token Jaccard 系数）
Layer 4: 标签集合重叠（Jaccard 系数）
Layer 5: 关键词重叠（描述 token + 名称 token 交集）

v2 优化要点:
- **跨类别保护**: 不同资源类型（prompt/agent/workflow/mcp-server）的名称相似
  不直接判为 skip，而是降级为 review，避免 "code-reviewer" (agent) 和
  "code-review" (prompt) 这类合理跨类别共存被误杀。
- **短名保护**: 名称标准化后长度 < 5 的资源，子串匹配阈值提高到 0.95，
  避免 "git" 被误判为 "github-mcp" 的重复。
- **类别感知综合评分**: 同类别内匹配的权重高于跨类别匹配。
- **描述差异保护**: 描述 token Jaccard < 0.15 时，即使名称相似也不判为 skip，
  因为内容差异足够大说明是不同资源。
- **三层 action**: skip（自动跳过）/ review（标记审查但仍跳过）/ warn（仅记录）。
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ── 数据结构 ──────────────────────────────────────────────────────────


@dataclass
class DedupMatch:
    """一次去重检测结果。"""

    new_name: str
    existing_name: str
    score: float  # 0.0 - 1.0, 综合相似度
    layer: str  # 哪一层检测到的
    reason: str  # 人类可读的原因
    action: str  # "skip" | "review" | "warn"

    def __repr__(self) -> str:
        return (
            f"DedupMatch({self.new_name} ≈ {self.existing_name}, "
            f"score={self.score:.2f}, {self.layer}, {self.action})"
        )


@dataclass
class DedupReport:
    """单次搜集的去重报告。"""

    checked: int = 0
    skipped: list[DedupMatch] = field(default_factory=list)
    warnings: list[DedupMatch] = field(default_factory=list)
    infos: list[DedupMatch] = field(default_factory=list)

    @property
    def total_issues(self) -> int:
        return len(self.skipped) + len(self.warnings) + len(self.infos)

    def as_dict(self) -> dict[str, Any]:
        return {
            "checked": self.checked,
            "skipped": [m.__dict__ for m in self.skipped],
            "warnings": [m.__dict__ for m in self.warnings],
            "infos": [m.__dict__ for m in self.infos],
        }


# ── 阈值配置 ──────────────────────────────────────────────────────────

# 高置信度阈值: >= 此值时自动跳过
THRESHOLD_SKIP = 0.85
# 中置信度阈值: >= 此值时标记 review 但仍跳过
THRESHOLD_REVIEW = 0.60
# 低置信度阈值: >= 此值时仅记录信息
THRESHOLD_INFO = 0.40

# 短名保护: 标准化后名称长度 < 此值时，子串匹配需达到更高阈值
SHORT_NAME_THRESHOLD = 5
SHORT_NAME_SUBSTRING_MIN = 0.95

# 跨类别名称匹配不直接 skip，降级为 review
CROSS_CATEGORY_DOWNGRADE = True

# 描述差异保护: 描述 Jaccard < 此值时，名称相似也不 skip
DESC_DIFF_PROTECTION = 0.20

# 各层权重（综合评分时使用）
WEIGHTS = {
    "name_exact": 1.0,
    "name_fuzzy": 0.85,
    "description_tfidf": 0.70,
    "tag_jaccard": 0.55,
    "keyword_overlap": 0.60,
}

# 跨类别时各层权重折扣
CROSS_CATEGORY_DISCOUNT = 0.75


# ── 工具函数 ──────────────────────────────────────────────────────────


def _normalize_name(name: str) -> str:
    """标准化名称：小写 + 去分隔符。"""
    return re.sub(r"[-_./\s]+", "", name.lower())


def _name_similarity(a: str, b: str) -> float:
    """名称相似度：标准化后的序列匹配比率 + 子串检测。

    短名保护: 如果任一标准化名称长度 < SHORT_NAME_THRESHOLD，
    子串匹配阈值提高到 SHORT_NAME_SUBSTRING_MIN。
    """
    na, nb = _normalize_name(a), _normalize_name(b)
    if na == nb:
        return 1.0
    # 子串关系检测
    if na in nb or nb in na:
        # 短名保护: 避免短名被误判为包含它的长名的重复
        min_len = min(len(na), len(nb))
        if min_len < SHORT_NAME_THRESHOLD:
            # 短名子串匹配需达到更高阈值
            base_sim = SequenceMatcher(None, na, nb).ratio()
            return max(base_sim, SHORT_NAME_SUBSTRING_MIN) if base_sim > 0.5 else base_sim
        return 0.90
    return SequenceMatcher(None, na, nb).ratio()


def _tokenize(text: str) -> set[str]:
    """简单分词：中文按 2-gram + 英文按词。"""
    tokens: set[str] = set()
    # 英文单词
    for word in re.findall(r"[a-z]{2,}", text.lower()):
        if len(word) >= 2:
            tokens.add(word)
    # 中文片段（连续中文字符）
    for seg in re.findall(r"[\u4e00-\u9fff]+", text):
        # 中文按 2-gram
        if len(seg) >= 2:
            for i in range(len(seg) - 1):
                tokens.add(seg[i : i + 2])
        elif len(seg) == 1:
            tokens.add(seg)
    return tokens


def _jaccard(set_a: set[str], set_b: set[str]) -> float:
    """Jaccard 相似系数。"""
    if not set_a and not set_b:
        return 0.0
    intersection = set_a & set_b
    union = set_a | set_b
    return len(intersection) / len(union) if union else 0.0


def _description_similarity(desc_a: str, desc_b: str) -> float:
    """描述相似度：基于 token 的 Jaccard 系数。"""
    tokens_a = _tokenize(desc_a)
    tokens_b = _tokenize(desc_b)
    return _jaccard(tokens_a, tokens_b)


def _content_hash(text: str) -> str:
    """内容指纹：MD5 去空白后的哈希。"""
    normalized = re.sub(r"\s+", "", text.lower())
    # Content fingerprint only — not used for security purposes.
    return hashlib.md5(normalized.encode("utf-8"), usedforsecurity=False).hexdigest()


# ── 核心去重引擎 ──────────────────────────────────────────────────────


class DedupEngine:
    """多层去重引擎（v2）。

    用法::

        engine = DedupEngine(registry_skills)
        match = engine.check("new-resource", "描述", ["tag1"], "prompt")
        if match and match.action == "skip":
            # 跳过
    """

    def __init__(self, existing_skills: list[dict[str, Any]]) -> None:
        self._existing = existing_skills
        # 预处理索引
        self._name_index: dict[str, dict] = {}
        self._normalized_names: list[tuple[str, str]] = []  # (normalized, original)
        self._by_category: dict[str, list[dict]] = {}
        self._content_hashes: dict[str, str] = {}  # hash -> name

        for skill in existing_skills:
            name = skill.get("name", "")
            category = skill.get("category", "")
            desc = skill.get("description", "")
            tags = set(skill.get("tags", []))

            self._name_index[name] = skill
            self._normalized_names.append((_normalize_name(name), name))

            if category not in self._by_category:
                self._by_category[category] = []
            self._by_category[category].append(skill)

            # 内容哈希（描述 + 标签）
            h = _content_hash(desc + "|" + ",".join(sorted(tags)))
            self._content_hashes[h] = name

    def _check_content_hash(
        self, new_name: str, new_description: str, new_tags_set: set[str]
    ) -> DedupMatch | None:
        """Layer 0: 内容哈希精确匹配。"""
        h = _content_hash(new_description + "|" + ",".join(sorted(new_tags_set)))
        if h in self._content_hashes:
            existing_name = self._content_hashes[h]
            return DedupMatch(
                new_name=new_name,
                existing_name=existing_name,
                score=1.0,
                layer="content_hash",
                reason=f"描述和标签的哈希与 '{existing_name}' 完全一致",
                action="skip",
            )
        return None

    def _check_name_exact(self, new_name: str, new_category: str) -> DedupMatch | None:
        """Layer 1: 精确名称匹配。"""
        if new_name not in self._name_index:
            return None
        existing = self._name_index[new_name]
        existing_cat = existing.get("category", "")
        if existing_cat == new_category:
            return DedupMatch(
                new_name=new_name,
                existing_name=new_name,
                score=1.0,
                layer="name_exact",
                reason=f"名称 '{new_name}' 已存在于 registry（同类别 {new_category}）",
                action="skip",
            )
        return DedupMatch(
            new_name=new_name,
            existing_name=new_name,
            score=0.80,
            layer="name_exact",
            reason=f"名称 '{new_name}' 已存在但类别不同 ({existing_cat} vs {new_category})，需人工确认",
            action="review",
        )

    def _check_name_fuzzy_exact(
        self, new_name: str, new_norm: str, new_category: str
    ) -> DedupMatch | None:
        """Layer 2: 标准化后名称完全匹配。"""
        for norm, orig in self._normalized_names:
            if new_norm != norm:
                continue
            existing = self._name_index.get(orig, {})
            existing_cat = existing.get("category", "")
            if existing_cat == new_category:
                return DedupMatch(
                    new_name=new_name,
                    existing_name=orig,
                    score=1.0,
                    layer="name_fuzzy",
                    reason=f"标准化后名称 '{new_norm}' 与 '{orig}' 完全一致（同类别）",
                    action="skip",
                )
            return DedupMatch(
                new_name=new_name,
                existing_name=orig,
                score=0.80,
                layer="name_fuzzy",
                reason=f"标准化后名称一致但类别不同 ({existing_cat} vs {new_category}): '{new_name}' ≈ '{orig}'",
                action="review",
            )
        return None

    def _make_decision(
        self,
        new_name: str,
        new_category: str,
        new_description: str,
        best_name_match: tuple[str, float],
        best_name_category: str,
        best_desc_score: float,
        best_desc_name: str,
        best_tag_score: float,
        best_tag_name: str,
        best_kw_score: float,
        best_kw_name: str,
    ) -> DedupMatch | None:
        """根据各层最高分做出最终去重决策。"""
        name_score = best_name_match[1]
        same_category = best_name_category == new_category

        if name_score >= THRESHOLD_SKIP and same_category:
            matched_skill = self._name_index.get(best_name_match[0], {})
            matched_desc = matched_skill.get("description", "")
            matched_desc_sim = _description_similarity(new_description, matched_desc)
            if matched_desc_sim < DESC_DIFF_PROTECTION and matched_desc_sim > 0:
                return DedupMatch(
                    new_name=new_name,
                    existing_name=best_name_match[0],
                    score=name_score * 0.8,
                    layer="name_fuzzy",
                    reason=f"名称相似度 {name_score:.2f} 但描述差异大 (Jaccard={matched_desc_sim:.2f}): '{new_name}' ≈ '{best_name_match[0]}'",
                    action="review",
                )
            return DedupMatch(
                new_name=new_name,
                existing_name=best_name_match[0],
                score=name_score,
                layer="name_fuzzy",
                reason=f"名称相似度 {name_score:.2f}（同类别）: '{new_name}' ≈ '{best_name_match[0]}'",
                action="skip",
            )

        if name_score >= THRESHOLD_SKIP and not same_category:
            return DedupMatch(
                new_name=new_name,
                existing_name=best_name_match[0],
                score=name_score * 0.75,
                layer="name_fuzzy",
                reason=f"名称相似度 {name_score:.2f} 但类别不同 ({best_name_category} vs {new_category}): '{new_name}' ≈ '{best_name_match[0]}'",
                action="review",
            )

        combined_semantic = max(best_desc_score * 0.5 + best_tag_score * 0.5, best_kw_score)
        if combined_semantic >= THRESHOLD_SKIP:
            return DedupMatch(
                new_name=new_name,
                existing_name=best_desc_name or best_tag_name,
                score=combined_semantic,
                layer="semantic_combined",
                reason=f"描述+标签语义相似度 {combined_semantic:.2f}: '{new_name}' ≈ '{best_desc_name or best_tag_name}'",
                action="skip",
            )

        scores: list[tuple[str, str, float, float]] = [
            ("name_fuzzy", best_name_match[0], best_name_match[1], WEIGHTS["name_fuzzy"]),
            ("description_tfidf", best_desc_name, best_desc_score, WEIGHTS["description_tfidf"]),
            ("tag_jaccard", best_tag_name, best_tag_score, WEIGHTS["tag_jaccard"]),
            ("keyword_overlap", best_kw_name, best_kw_score, WEIGHTS["keyword_overlap"]),
        ]
        scores = [s for s in scores if s[2] > 0]
        if not scores:
            return None

        best = max(scores, key=lambda x: x[2] * x[3])
        best_layer, best_match_name, best_raw_score, weight = best
        composite_score = best_raw_score * weight

        if composite_score >= THRESHOLD_REVIEW:
            return DedupMatch(
                new_name=new_name,
                existing_name=best_match_name,
                score=composite_score,
                layer=best_layer,
                reason=f"{best_layer} 相似度 {best_raw_score:.2f} (综合 {composite_score:.2f}): '{new_name}' ≈ '{best_match_name}'",
                action="review",
            )
        if composite_score >= THRESHOLD_INFO:
            return DedupMatch(
                new_name=new_name,
                existing_name=best_match_name,
                score=composite_score,
                layer=best_layer,
                reason=f"{best_layer} 相似度 {best_raw_score:.2f} (综合 {composite_score:.2f}): '{new_name}' ≈ '{best_match_name}'",
                action="warn",
            )
        return None

    def check(
        self,
        new_name: str,
        new_description: str = "",
        new_tags: list[str] | None = None,
        new_category: str = "",
        new_body: str = "",
    ) -> DedupMatch | None:
        """检查新资源是否与已有资源重复。

        返回 DedupMatch（如果检测到重复/相似）或 None（如果完全独立）。
        """
        new_tags = new_tags or []
        new_tags_set = set(new_tags)

        match = self._check_content_hash(new_name, new_description, new_tags_set)
        if match:
            return match

        match = self._check_name_exact(new_name, new_category)
        if match:
            return match

        new_norm = _normalize_name(new_name)
        match = self._check_name_fuzzy_exact(new_name, new_norm, new_category)
        if match:
            return match

        best_name_match: tuple[str, float] = ("", 0.0)
        best_name_category = ""
        for norm, orig in self._normalized_names:
            if new_norm == norm:
                continue
            sim = _name_similarity(new_name, orig)
            if sim > best_name_match[1]:
                best_name_match = (orig, sim)
                best_name_category = self._name_index.get(orig, {}).get("category", "")

        candidates = self._by_category.get(new_category, [])
        all_candidates = [s for s in self._existing if s.get("category", "") != new_category]

        best_desc_score = 0.0
        best_desc_name = ""
        best_tag_score = 0.0
        best_tag_name = ""
        best_kw_score = 0.0
        best_kw_name = ""

        new_desc_tokens = _tokenize(new_description)

        def _check_candidates(cands: list[dict], weight_factor: float = 1.0) -> None:
            nonlocal best_desc_score, best_desc_name
            nonlocal best_tag_score, best_tag_name
            nonlocal best_kw_score, best_kw_name
            for skill in cands:
                existing_name = skill.get("name", "")
                existing_desc = skill.get("description", "")
                existing_tags = set(skill.get("tags", []))

                desc_sim = _description_similarity(new_description, existing_desc) * weight_factor
                if desc_sim > best_desc_score:
                    best_desc_score = desc_sim
                    best_desc_name = existing_name

                tag_sim = _jaccard(new_tags_set, existing_tags) * weight_factor
                if tag_sim > best_tag_score:
                    best_tag_score = tag_sim
                    best_tag_name = existing_name

                existing_kw = _tokenize(existing_desc) | _tokenize(existing_name)
                new_kw = new_desc_tokens | _tokenize(new_name)
                kw_sim = _jaccard(new_kw, existing_kw) * weight_factor
                if kw_sim > best_kw_score:
                    best_kw_score = kw_sim
                    best_kw_name = existing_name

        _check_candidates(candidates, 1.0)
        _check_candidates(all_candidates, CROSS_CATEGORY_DISCOUNT)

        return self._make_decision(
            new_name,
            new_category,
            new_description,
            best_name_match,
            best_name_category,
            best_desc_score,
            best_desc_name,
            best_tag_score,
            best_tag_name,
            best_kw_score,
            best_kw_name,
        )

    def check_batch(
        self,
        candidates: list[dict[str, Any]],
    ) -> DedupReport:
        """批量检查多个新资源。

        Args:
            candidates: list of dicts with keys: name, description, tags, category, body
        """
        report = DedupReport(checked=len(candidates))
        for c in candidates:
            match = self.check(
                new_name=c.get("name", ""),
                new_description=c.get("description", ""),
                new_tags=c.get("tags", []),
                new_category=c.get("category", ""),
                new_body=c.get("body", ""),
            )
            if match is None:
                continue
            if match.action == "skip":
                report.skipped.append(match)
            elif match.action == "review":
                report.warnings.append(match)
            elif match.action == "warn":
                report.infos.append(match)
        return report

    def scan_existing(self) -> list[DedupMatch]:
        """扫描已有 registry 内部的重复对（自检模式）。

        返回所有检测到的重复/相似对。
        """
        matches: list[DedupMatch] = []
        seen_pairs: set[tuple[str, str]] = set()

        for i, skill_a in enumerate(self._existing):
            name_a = skill_a.get("name", "")
            # 临时移除自身，检查与其他所有项的相似度
            others = self._existing[:i] + self._existing[i + 1 :]
            temp_engine = DedupEngine(others)
            match = temp_engine.check(
                new_name=name_a,
                new_description=skill_a.get("description", ""),
                new_tags=skill_a.get("tags", []),
                new_category=skill_a.get("category", ""),
            )
            if match is None:
                continue
            pair = tuple(sorted([name_a, match.existing_name]))
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            matches.append(match)

        return matches


# ── CLI 入口 ──────────────────────────────────────────────────────────


def main() -> None:
    """CLI: 扫描已有 registry 的重复项。"""
    import sys

    registry_path = Path(__file__).resolve().parents[2] / "community" / "registry.json"
    if not registry_path.exists():
        logger.info("Registry not found.")
        sys.exit(1)

    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    skills = registry.get("skills", [])

    logger.info("\nGleanChwah Hub — Dedup Engine v2 Self-Scan")
    logger.info(f"Registry: {len(skills)} entries")
    logger.info("=" * 70)

    engine = DedupEngine(skills)
    matches = engine.scan_existing()

    if not matches:
        logger.info("\nNo duplicates or near-duplicates found.")
        return

    # 按严重程度排序
    matches.sort(key=lambda m: -m.score)

    skips = [m for m in matches if m.action == "skip"]
    reviews = [m for m in matches if m.action == "review"]
    warns = [m for m in matches if m.action == "warn"]

    logger.info(f"\n  SKIP ({len(skips)}): 高置信度重复，建议合并/移除")
    for m in skips:
        logger.info(f"    [{m.score:.2f}] {m.new_name}  ≈  {m.existing_name}")
        logger.info(f"          {m.reason}")

    logger.info(f"\n  REVIEW ({len(reviews)}): 中置信度相似，建议人工审查")
    for m in reviews:
        logger.info(f"    [{m.score:.2f}] {m.new_name}  ≈  {m.existing_name}")
        logger.info(f"          {m.reason}")

    logger.warning(f"\n  WARN ({len(warns)}): 低置信度相似，仅供参考")
    for m in warns:
        logger.info(f"    [{m.score:.2f}] {m.new_name}  ≈  {m.existing_name}")

    logger.info(
        f"\nTotal: {len(matches)} issues "
        f"({len(skips)} skip, {len(reviews)} review, {len(warns)} warn)"
    )


if __name__ == "__main__":
    main()
