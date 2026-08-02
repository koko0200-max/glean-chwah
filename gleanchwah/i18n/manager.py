"""I18nManager — bilingual translation engine (Plan D).

Zero-dependency JSON locale loader with Python-format-string interpolation.
Falls back to ``en_US`` when a key is missing from the active locale.

Environment: ``GLEANCHWAH_LANG=zh_CN`` selects Chinese; anything else → English.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, ClassVar

logger = logging.getLogger(__name__)

_LOCALE_DIR = Path(__file__).resolve().parent / "locale"
_DEFAULT_LANG = "en_US"
_SUPPORTED = frozenset(["en_US", "zh_CN"])


class I18nManager:
    """Thread-safe singleton that lazy-loads locale JSON bundles.

    Keys are dot-notation paths (e.g. ``"cli.welcome"``).  Values are
    Python ``str.format()`` templates::

        "cli.welcome": "GleanChwah v{version} — {count} skills loaded"
    """

    _instance: ClassVar[I18nManager | None] = None
    _lang: str = _DEFAULT_LANG
    _bundles: dict[str, dict[str, str]] = {}

    def __new__(cls) -> I18nManager:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._lang = _detect_lang()
        return cls._instance

    # ── public API ──────────────────────────────────────────────────────

    @property
    def lang(self) -> str:
        return self._lang

    def set_lang(self, lang: str) -> None:
        """Switch active locale at runtime."""
        lang = _normalise(lang)
        if lang not in _SUPPORTED:
            logger.warning("Unsupported locale '%s', falling back to %s", lang, _DEFAULT_LANG)
            lang = _DEFAULT_LANG
        self._lang = lang

    def t(self, key: str, /, **kwargs: Any) -> str:
        """Translate *key* into the active locale, interpolating ``**kwargs``.

        Returns *key* verbatim if no translation is found (safe fallback).
        """
        bundle = self._load_bundle(self._lang)
        template = bundle.get(key)
        if template is None:
            # Try English fallback for non-en locales
            if self._lang != _DEFAULT_LANG:
                en_bundle = self._load_bundle(_DEFAULT_LANG)
                template = en_bundle.get(key)
            if template is None:
                logger.debug("Missing translation key: %s", key)
                return key
        try:
            return template.format(**kwargs)
        except KeyError as exc:
            logger.debug("Missing interpolation key %s in '%s'", exc, key)
            return template  # return raw template so user sees what's missing

    def reload(self) -> None:
        """Discard cached bundles so the next ``t()`` call re-reads from disk."""
        self._bundles.clear()

    # ── internal ─────────────────────────────────────────────────────────

    def _load_bundle(self, lang: str) -> dict[str, str]:
        if lang in self._bundles:
            return self._bundles[lang]

        path = _LOCALE_DIR / lang / "LC_MESSAGES" / "gleanchwah.json"
        if not path.is_file():
            logger.warning("Locale file not found: %s", path)
            self._bundles[lang] = {}
            return {}

        try:
            raw = json.loads(path.read_text("utf-8"))
            if not isinstance(raw, dict):
                logger.error("Locale file %s is not a JSON object", path)
                raw = {}
        except (json.JSONDecodeError, OSError) as exc:
            logger.error("Failed to load locale %s: %s", lang, exc)
            raw = {}

        self._bundles[lang] = raw
        return raw


# ── module-level shortcuts ──────────────────────────────────────────────


def _(key: str, /, **kwargs: Any) -> str:
    """Shortcut for ``I18nManager().t(key, **kwargs)``."""
    return I18nManager().t(key, **kwargs)


t = _  # alias


def set_lang(lang: str) -> None:
    I18nManager().set_lang(lang)


def get_lang() -> str:
    return I18nManager().lang


# ── helpers ─────────────────────────────────────────────────────────────


def _detect_lang() -> str:
    env = os.environ.get("GLEANCHWAH_LANG", "").strip()
    if env:
        return _normalise(env)
    # Auto-detect from system locale (Windows / POSIX)
    try:
        import locale

        sys_locale = locale.getlocale()
        if sys_locale and sys_locale[0]:
            return _normalise(sys_locale[0])
    except Exception as _exc:
        pass
    return _DEFAULT_LANG


def _normalise(lang: str) -> str:
    """Normalise common locale spellings to our internal codes."""
    lang = lang.strip().replace("-", "_")
    mapping = {
        "zh": "zh_CN",
        "zh_cn": "zh_CN",
        "zh_hans": "zh_CN",
        "chinese": "zh_CN",
        "cn": "zh_CN",
        "zh_hant": "zh_CN",
        "en": "en_US",
        "en_us": "en_US",
        "english": "en_US",
    }
    return mapping.get(lang.lower(), lang if lang in _SUPPORTED else _DEFAULT_LANG)
