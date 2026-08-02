"""translate - Translate text between languages using LLM call or stub."""

from __future__ import annotations

from typing import Any

skill_meta = {
    "name": "translate",
    "description": "Translate text between languages",
    "category": "text",
    "version": "1.0.0",
}


async def execute(args: dict, context: dict) -> str:
    """Translate text from one language to another.

    Args:
      - text (str): Text to translate (required)
      - source (str): Source language code (e.g. "en", "zh", "ja", "auto" for auto-detect)
      - target (str): Target language code (e.g. "zh", "en", "fr", "de") (default "zh")
      - engine (str): Translation engine: "llm" (default), "stub"

    Uses the context's model_factory to call an LLM for translation.
    Falls back to a simple stub if no model_factory available.
    """
    text = args.get("text", "")
    source = args.get("source", "auto")
    target = args.get("target", "zh")
    engine = args.get("engine", "llm")
    logger = context.get("logger")

    if not text:
        return "❌ No text provided."

    if logger:
        logger.debug(
            "translate: source=%s target=%s engine=%s len=%d", source, target, engine, len(text)
        )

    try:
        if engine == "llm":
            return await _llm_translate(text, source, target, context, logger)
        elif engine == "stub":
            return _stub_translate(text, source, target)
        else:
            return f"❌ Unknown engine: {engine}"
    except Exception as e:
        return f"❌ Translation error: {e}"


async def _llm_translate(text: str, source: str, target: str, context: dict, logger: Any) -> str:
    """Use the model factory to translate text."""
    model_factory = context.get("model_factory")
    if not model_factory:
        if logger:
            logger.debug("translate: no model_factory, falling back to stub")
        return _stub_translate(text, source, target)

    lang_map = {
        "en": "English",
        "zh": "Chinese",
        "ja": "Japanese",
        "ko": "Korean",
        "fr": "French",
        "de": "German",
        "es": "Spanish",
        "pt": "Portuguese",
        "ru": "Russian",
        "it": "Italian",
        "nl": "Dutch",
        "ar": "Arabic",
        "hi": "Hindi",
        "th": "Thai",
        "vi": "Vietnamese",
    }

    source_name = lang_map.get(source, source) if source != "auto" else "the source language"
    target_name = lang_map.get(target, target)

    prompt = (
        f"Translate the following text from {source_name} to {target_name}.\n"
        f"Return ONLY the translated text, no explanations.\n\n"
        f"{text}"
    )

    try:
        # Use model_factory.chat() - the standard GleanChwah LLM interface
        messages = [{"role": "user", "content": prompt}]
        response = await model_factory.chat(
            provider="deepseek",
            model="deepseek-chat",
            messages=messages,
            temperature=0.3,
            max_tokens=len(text) * 2 + 100,
        )
        result = response.strip()

        # Clean up quotes if the model wrapped the translation
        result = result.strip('"').strip("'").strip()

        # Build info header
        info_parts = [f"🌐 Translation ({source} → {target})"]
        if len(text) > 200:
            info_parts.append(f"   Original ({len(text)} chars) → Result ({len(result)} chars)")

        return "\n".join(info_parts) + "\n\n" + result

    except Exception as e:
        if logger:
            logger.warning("translate: LLM call failed: %s", e)
        return _stub_translate(text, source, target)


def _stub_translate(text: str, source: str, target: str) -> str:
    """Simple stub translation for development/testing."""
    target_names = {
        "en": "English",
        "zh": "Chinese",
        "ja": "Japanese",
        "fr": "French",
        "de": "German",
        "es": "Spanish",
        "ko": "Korean",
        "ru": "Russian",
    }

    target_name = target_names.get(target, target)
    info = f"🌐 [STUB] Translation ({source} → {target_name})\n"
    info += "   ⚠️ This is a stub — install a translation engine or use llm mode.\n\n"
    info += f"[Translated version of: {text[:200]}]"
    if len(text) > 200:
        info += "..."

    return info
