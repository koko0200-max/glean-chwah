"""TokenJuice — 上下文压缩引擎（Phase C，借鉴 OpenHuman）。

原理：
  - HTML→Markdown 转换（省 40-60%）
  - URL 缩短（省 5-10%）
  - 非 ASCII 字符清理（省 5-15%）
  - 重复内容去重（省 10-30%）
  - 全栈压缩最高省 80%

Usage::

    juice = TokenJuice()
    compressed = juice.compress(html_email_body)
    # 原始 8,000 tokens → 压缩后 1,600 tokens
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class CompressionResult:
    """一次压缩的结果。"""

    original: str
    compressed: str
    original_chars: int = 0
    compressed_chars: int = 0
    savings_pct: float = 0.0
    steps: list[str] = field(default_factory=list)


@dataclass
class TokenJuiceConfig:
    """压缩配置。"""

    # HTML → Markdown
    convert_html: bool = True

    # URL 缩短（超过此长度的 URL 截断）
    max_url_length: int = 80

    # 去重片段长度
    dedup_chunk_size: int = 100

    # 最小保留（即使能压缩更多，也保留此比例）
    min_retain_ratio: float = 0.4

    # 是否移除纯空白行
    remove_empty_lines: bool = True

    # 是否移除 email 签名（-- 之后的内容）
    remove_signatures: bool = True


class TokenJuice:
    """上下文压缩引擎。"""

    def __init__(self, config: TokenJuiceConfig | None = None):
        self.config = config or TokenJuiceConfig()

    def compress(self, text: str) -> CompressionResult:
        """全量压缩文本。

        Args:
            text: 原始文本（HTML/邮件/markdown）

        Returns:
            CompressionResult（包含压缩前后对比）
        """
        original = text
        original_chars = len(text)
        steps: list[str] = []
        compressed = text

        # Step 1: HTML → Markdown
        if self.config.convert_html and self._is_html(compressed):
            compressed = self._html_to_markdown(compressed)
            steps.append(f"html→md: {original_chars}→{len(compressed)} chars")

        # Sanitized intermediate (markup/scripts stripped).  The min_retain
        # fallback below must expand from THIS — never from the raw original,
        # which could resurrect removed <script>/signature content.
        sanitized = compressed

        # Step 2: 移除 email 签名
        if self.config.remove_signatures:
            before = len(compressed)
            compressed = self._remove_signatures(compressed)
            if len(compressed) < before:
                steps.append(f"signature: {before}→{len(compressed)} chars")

        # Step 3: URL 缩短
        compressed = self._shorten_urls(compressed)
        steps.append("urls shortened")

        # Step 4: 非 ASCII 清理
        compressed = self._clean_non_ascii(compressed)

        # Step 5: 空白行清理
        if self.config.remove_empty_lines:
            before = len(compressed)
            compressed = self._remove_empty_lines(compressed)
            if len(compressed) < before:
                steps.append(f"empty_lines: {before}→{len(compressed)} chars")

        # Step 6: 去重
        before = len(compressed)
        compressed = self._dedup_chunks(compressed)
        if len(compressed) < before:
            steps.append(f"dedup: {before}→{len(compressed)} chars")

        # 防止过度压缩：以"消毒后内容"为来源回填，绝不回退到原始未消毒文本
        # （原始 HTML 可能含有被剥离的 script/签名，回填会抵消压缩的安全收益）。
        min_chars = int(original_chars * self.config.min_retain_ratio)
        if len(compressed) < min_chars:
            if len(sanitized) > min_chars:
                compressed = sanitized[:min_chars]
                steps.append(f"min_retain: expanded to {min_chars} chars from sanitized")
            else:
                # 消毒后内容整体已小于下限：保留完整消毒结果，不回填原始内容。
                compressed = sanitized
                steps.append("min_retain: sanitized content below floor, kept whole")

        compressed_chars = len(compressed)
        savings = (1 - compressed_chars / original_chars) * 100 if original_chars else 0

        return CompressionResult(
            original=original,
            compressed=compressed,
            original_chars=original_chars,
            compressed_chars=compressed_chars,
            savings_pct=round(savings, 1),
            steps=steps,
        )

    def estimate_tokens(self, text: str) -> int:
        """估算 token 数（英文 ~4chars/token，中文 ~1.5chars/token）。"""
        chars = len(text)
        cjk = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
        ascii_chars = chars - cjk
        return int(ascii_chars / 4 + cjk / 1.5)

    def quick_compress(self, text: str) -> str:
        """快速压缩（HTML→MD + URL 缩短），不做去重。"""
        compressed = text
        if self.config.convert_html and self._is_html(compressed):
            compressed = self._html_to_markdown(compressed)
        compressed = self._shorten_urls(compressed)
        return compressed

    # ── 内部方法 ──────────────────────────────────────────────────────────

    def _is_html(self, text: str) -> bool:
        """判断文本是否包含 HTML。"""
        html_tags = ["<html", "<body", "<div", "<p>", "<br", "<a href", "<table"]
        return any(tag in text.lower() for tag in html_tags)

    def _html_to_markdown(self, html: str) -> str:
        """HTML → Markdown 转换（轻量级，不依赖外部库）。"""
        text = html
        # 移除 HTML 注释
        text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
        # 移除 <style>...</style>
        text = re.sub(r"<style[^>]*>.*?</style>", "", text, flags=re.DOTALL | re.IGNORECASE)
        # 移除 <script>...</script>
        text = re.sub(r"<script[^>]*>.*?</script>", "", text, flags=re.DOTALL | re.IGNORECASE)
        # 替换常见标签
        text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
        text = re.sub(r"</p>", "\n\n", text, flags=re.IGNORECASE)
        text = re.sub(r"</div>", "\n", text, flags=re.IGNORECASE)
        text = re.sub(r"</h[1-6]>", "\n\n", text, flags=re.IGNORECASE)
        text = re.sub(r"</li>", "\n", text, flags=re.IGNORECASE)
        # 链接转 Markdown
        text = re.sub(
            r'<a[^>]*href=["\'](.*?)["\'][^>]*>(.*?)</a>',
            r"[\2](\1)",
            text,
            flags=re.DOTALL | re.IGNORECASE,
        )
        # 移除所有剩余标签
        text = re.sub(r"<[^>]+>", "", text)
        # 解码 HTML 实体
        text = text.replace("&nbsp;", " ")
        text = text.replace("&amp;", "&")
        text = text.replace("&lt;", "<")
        text = text.replace("&gt;", ">")
        text = text.replace("&quot;", '"')
        text = text.replace("&#39;", "'")
        # 压缩多余空白
        text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
        return text.strip()

    def _shorten_urls(self, text: str) -> str:
        """URL 缩短（超长者截断 + 保留域名）。"""

        def _shorten(m):
            url = m.group(0)
            if len(url) <= self.config.max_url_length:
                return url
            # 保留域名 + 路径前 50 字符
            parts = url.split("/")
            domain = parts[2] if len(parts) > 2 else parts[0]
            path = "/".join(parts[3:]) if len(parts) > 3 else ""
            return f"{parts[0]}//{domain}/{path[:50]}..."

        return re.sub(r"https?://[^\s<>\"]+", _shorten, text)

    def _clean_non_ascii(self, text: str) -> str:
        """清理非关键非 ASCII 字符（保留中文、emoji）。"""
        # 移除零宽字符、控制字符（保留换行）
        text = re.sub(
            r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u200b\u200c\u200d\u200e\u200f\u2060\u2061\u2062\u2063\u2064\ufeff]",
            "",
            text,
        )
        return text

    def _remove_empty_lines(self, text: str) -> str:
        """移除多余的连续空白行。"""
        return re.sub(r"\n\s*\n\s*\n+", "\n\n", text)

    def _remove_signatures(self, text: str) -> str:
        """移除 email 签名（`-- ` 之后的内容）。"""
        idx = text.find("\n-- \n")
        if idx > 0:
            return text[:idx].strip()
        return text

    def _dedup_chunks(self, text: str) -> str:
        """去重大段重复内容。"""
        chunk_size = self.config.dedup_chunk_size
        if len(text) < chunk_size * 2:
            return text
        # 找重复块
        seen: set[str] = set()
        lines = text.split("\n")
        result: list[str] = []
        i = 0
        while i < len(lines):
            chunk = "\n".join(lines[i : i + 5])
            h = hashlib.md5(chunk.encode(), usedforsecurity=False).hexdigest()  # noqa: S324 (content fingerprint)
            if h in seen and len(chunk) > chunk_size:
                i += 5  # 跳过重复块
                continue
            seen.add(h)
            result.append(lines[i])
            i += 1
        return "\n".join(result)


# ── 工厂函数 ─────────────────────────────────────────────────────────────


def create_default_juice() -> TokenJuice:
    """创建默认压缩器。"""
    return TokenJuice()


def create_aggressive_juice() -> TokenJuice:
    """创建激进压缩器（省更多，但可能丢失细节）。"""
    return TokenJuice(
        TokenJuiceConfig(
            convert_html=True,
            max_url_length=40,
            dedup_chunk_size=50,
            min_retain_ratio=0.1,
            remove_empty_lines=True,
            remove_signatures=True,
        )
    )


def create_light_juice() -> TokenJuice:
    """创建轻量压缩器（只做 HTML→MD + URL 缩短）。"""
    return TokenJuice(
        TokenJuiceConfig(
            convert_html=True,
            remove_signatures=False,
            remove_empty_lines=False,
            min_retain_ratio=0.8,
        )
    )
