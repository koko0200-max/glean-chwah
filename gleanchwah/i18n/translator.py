"""LLM-powered real-time translation layer for dynamic content (Plan D).

Used for reports, chart labels, and any content that can't be pre-bundled
in static locale JSON files.  Falls back gracefully to identity (no-op) when
no model_factory is available.

Usage::

    from gleanchwah.i18n.translator import Translator
    tr = Translator(model_factory)
    zh_text = await tr.translate("Q3 Sales Report", target="zh_CN")
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

_CACHE: dict[str, str] = {}
_MAX_CACHE = 500


class Translator:
    """Async LLM translator with LRU-ish cache."""

    def __init__(self, model_factory: Any = None) -> None:
        self._mf = model_factory

    async def translate(
        self,
        text: str,
        *,
        target: str = "zh_CN",
        source: str = "auto",
        provider: str = "deepseek",
        model: str = "deepseek-chat",
    ) -> str:
        """Translate *text* to *target* language, returning the translation.

        Returns *text* unchanged when no model_factory is configured.
        """
        if not text or not text.strip():
            return text

        cache_key = f"{source}:{target}:{text}"
        if cache_key in _CACHE:
            return _CACHE[cache_key]

        if self._mf is None:
            return text  # no-op fallback

        lang_map = {"zh_CN": "Simplified Chinese", "en_US": "English"}
        target_name = lang_map.get(target, target)
        source_name = lang_map.get(source, source) if source != "auto" else "auto-detect"

        prompt = (
            f"Translate the following text from {source_name} to {target_name}. "
            "Return ONLY the translated text, no explanations, no extra formatting.\n\n"
            f"Text: {text}"
        )

        try:
            messages = [{"role": "user", "content": prompt}]
            result = await self._mf.chat(provider=provider, model=model, messages=messages)
            translated = result.strip() if isinstance(result, str) else str(result).strip()
        except Exception as exc:
            logger.warning("Translation failed for '%s': %s", text[:80], exc)
            return text

        # Trim quote markers LLMs sometimes add
        for quote in ('"', "'"):
            if translated.startswith(quote) and translated.endswith(quote):
                translated = translated[1:-1]
                break
        for open_q, close_q in (("「", "」"), ("『", "』"), ("（", "）"), ("(", ")")):
            if translated.startswith(open_q) and translated.endswith(close_q):
                translated = translated[1:-1]
                break

        # Cache management
        if len(_CACHE) >= _MAX_CACHE:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[cache_key] = translated

        return translated

    async def translate_batch(
        self,
        texts: list[str],
        *,
        target: str = "zh_CN",
        **kwargs: Any,
    ) -> list[str]:
        """Translate multiple texts in one LLM call (fewer API round-trips)."""
        if not texts or self._mf is None:
            return texts

        lang_map = {"zh_CN": "Simplified Chinese", "en_US": "English"}
        target_name = lang_map.get(target, target)

        items = "\n".join(f"{i}. {t}" for i, t in enumerate(texts))
        prompt = (
            f"Translate each of the following numbered items to {target_name}. "
            "Return ONLY the translations in the same numbered format, one per line:\n\n"
            f"{items}"
        )

        try:
            messages = [{"role": "user", "content": prompt}]
            result = await self._mf.chat(**{**kwargs, "messages": messages})
            raw = result.strip() if isinstance(result, str) else str(result).strip()
        except Exception as exc:
            logger.warning("Batch translation failed: %s", exc)
            return texts

        # Parse numbered output
        translated = texts[:]  # fallback = original
        for line in raw.split("\n"):
            line = line.strip()
            if not line:
                continue
            # Expect "0. translated text" or "0 translated text"
            try:
                dot = line.index(".")
                idx = int(line[:dot])
                rest = line[dot + 1 :].strip()
                if 0 <= idx < len(translated):
                    translated[idx] = rest
            except (ValueError, IndexError):
                continue

        return translated

    async def translate_for_report(
        self,
        report_dict: dict[str, Any],
        *,
        target: str = "zh_CN",
    ) -> dict[str, Any]:
        """Translate translatable string fields in a report dict in-place."""
        if target == "en_US" or self._mf is None:
            return report_dict

        # Collect all string leaf values
        import copy

        result = copy.deepcopy(report_dict)
        keys_to_translate: list[tuple[dict, str, str]] = []

        def collect(d: Any, path: str = "") -> None:
            if isinstance(d, dict):
                for k, v in d.items():
                    if k.endswith("_en") and isinstance(v, str) and v:
                        target_key = k[:-3]
                        d[target_key] = v  # already have English
                    elif isinstance(v, str) and v and not v.startswith("http"):
                        keys_to_translate.append((d, k, v))
                    else:
                        collect(v, f"{path}.{k}")
            elif isinstance(d, list):
                for item in d:
                    collect(item, path)

        collect(result)

        if not keys_to_translate:
            return result

        texts = [v for _, _, v in keys_to_translate]
        translated = await self.translate_batch(texts, target=target)

        for (d, k, _), t_val in zip(keys_to_translate, translated, strict=False):
            d[k] = t_val

        return result


def get_translator(model_factory: Any = None) -> Translator:
    """Get or create a Translator instance."""
    return Translator(model_factory)
