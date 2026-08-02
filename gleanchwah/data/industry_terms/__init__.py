"""Industry Terminology Dictionary Loader.

Loads and queries industry-specific terminology dictionaries (JSON).
Provides term_lookup() and term_explain() interfaces for semantic enhancement.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ── Constants ───────────────────────────────────────────────────────────

_DICT_DIR: Path = Path(__file__).parent
_LOADED: dict[str, dict[str, Any]] = {}
"""Cache of loaded dictionaries: {filename -> data}."""


def _load_dict(dict_name: str) -> dict[str, Any] | None:
    """Load a terminology dictionary JSON file by name (without .json)."""
    if dict_name in _LOADED:
        return _LOADED[dict_name]

    json_path = _DICT_DIR / f"{dict_name}.json"
    if not json_path.exists():
        logger.warning("Dictionary not found: %s", json_path)
        return None

    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
        _LOADED[dict_name] = data
        logger.info("Loaded dictionary: %s (%d terms)", dict_name, len(data.get("terms", {})))
        return data
    except Exception as exc:
        logger.error("Failed to load dictionary %s: %s", dict_name, exc)
        return None


def term_lookup(
    term: str,
    dict_name: str = "pipe_manufacturing",
) -> dict[str, Any] | None:
    """Look up a single term in the specified dictionary.

    Supports exact match and alias resolution.

    Args:
        term: The term to look up.
        dict_name: Dictionary file name (without .json).

    Returns:
        Term definition dict or None if not found.
    """
    data = _load_dict(dict_name)
    if data is None:
        return None

    terms: dict[str, Any] = data.get("terms", {})
    aliases: dict[str, str] = data.get("aliases_index", {})

    # 1. Exact match (case-insensitive)
    if term.lower() in {t.lower() for t in terms}:
        for t in terms:
            if t.lower() == term.lower():
                return {**terms[t], "lookup": t}

    # 2. Alias match
    alias_key = term.lower()
    normalized: dict[str, str] = {k.lower(): v for k, v in aliases.items()}
    if alias_key in normalized:
        canonical = normalized[alias_key]
        return {**terms.get(canonical, {}), "lookup": canonical} if canonical in terms else None

    # 3. Partial match in aliases
    for alias_lower, canonical in normalized.items():
        if alias_lower in alias_key or alias_key in alias_lower:
            return {**terms.get(canonical, {}), "lookup": canonical}

    return None


def term_explain(term: str, dict_name: str = "pipe_manufacturing") -> str:
    """Return a human-readable explanation of a term.

    Args:
        term: The term to explain.
        dict_name: Dictionary file name (without .json).

    Returns:
        Definition string or "未找到" if not found.
    """
    result = term_lookup(term, dict_name)
    if result is None:
        return f"术语「{term}」未在词典中找到"

    definition = result.get("definition", "无定义")
    category = result.get("category", "未知")
    context = result.get("context", "")
    examples = result.get("examples", [])

    parts = [f"【{term}】({category}) — {definition}"]
    if context:
        parts.append(f"  适用场景: {context}")
    if examples:
        parts.append(f"  用例: {'; '.join(examples)}")

    return "\n".join(parts)


def search_terms(
    keyword: str,
    dict_name: str = "pipe_manufacturing",
) -> list[dict[str, Any]]:
    """Search for terms matching a keyword (partial match in name/definition/context).

    Args:
        keyword: Search keyword.
        dict_name: Dictionary file name (without .json).

    Returns:
        List of matching term definitions.
    """
    data = _load_dict(dict_name)
    if data is None:
        return []

    terms: dict[str, Any] = data.get("terms", {})
    keyword_lower = keyword.lower()
    results: list[dict[str, Any]] = []

    for name, info in terms.items():
        # Search in name, definition, context, category
        searchable = (
            name + info.get("definition", "") + info.get("context", "") + info.get("category", "")
        ).lower()

        if keyword_lower in searchable:
            results.append({**info, "name": name})

    return results


def list_categories(dict_name: str = "pipe_manufacturing") -> dict[str, str]:
    """List all categories with their descriptions.

    Args:
        dict_name: Dictionary file name (without .json).

    Returns:
        Dict of {category_name: description}.
    """
    data = _load_dict(dict_name)
    if data is None:
        return {}

    return dict(data.get("categories", {}))


def get_dictionary_info(dict_name: str = "pipe_manufacturing") -> dict[str, Any] | None:
    """Return dictionary metadata: name, version, term count, industry.

    Args:
        dict_name: Dictionary file name (without .json).

    Returns:
        Dict with metadata fields or None.
    """
    data = _load_dict(dict_name)
    if data is None:
        return None

    return {
        "name": dict_name,
        "industry": data.get("industry", ""),
        "sub_industry": data.get("sub_industry", ""),
        "version": data.get("version", ""),
        "description": data.get("description", ""),
        "term_count": len(data.get("terms", {})),
        "category_count": len(data.get("categories", {})),
    }


__all__ = [
    "get_dictionary_info",
    "list_categories",
    "search_terms",
    "term_explain",
    "term_lookup",
]
