"""GleanChwah i18n — internationalisation & bilingual support.

Architecture (Plan D):
  ├── I18nManager  — singleton, lazy-loads JSON locale bundles
  ├── _()          — shortcut for t(key, **kwargs)
  ├── locale JSON  — en_US / zh_CN key → template pairs
  └── LLM layer    — optional real-time translation for reports/charts

Usage::

    from gleanchwah.i18n import _, set_lang
    set_lang("zh_CN")
    print(_("cli.welcome", version="0.5.0"))
"""

from .manager import I18nManager, _, get_lang, set_lang, t

__all__ = ["I18nManager", "_", "set_lang", "get_lang", "t"]
