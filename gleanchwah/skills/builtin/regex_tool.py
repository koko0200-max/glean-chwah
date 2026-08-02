"""regex_tool - Test regex patterns and extract matches"""

skill_meta = {
    "name": "regex_tool",
    "description": "Test regex patterns, extract matches, replace text",
    "category": "dev",
    "version": "1.0.0",
}

import re  # noqa: E402


async def execute(args: dict, context: dict) -> str:
    action = args.get("action", "match")
    pattern = args.get("pattern", "")
    text = args.get("text", "")
    replacement = args.get("replacement", "")
    flags_val = args.get("flags", 0)
    if not pattern:
        return "Error: 'pattern' required"
    if not text:
        return "Error: 'text' required"
    try:
        flags = 0
        if "i" in str(flags_val):
            flags |= re.IGNORECASE
        if "m" in str(flags_val):
            flags |= re.MULTILINE
        if "s" in str(flags_val):
            flags |= re.DOTALL
        if action == "match":
            m = re.search(pattern, text, flags)
            return f"Match: {m.group()}" if m else "No match"
        elif action == "findall":
            r = re.findall(pattern, text, flags)
            return f"Found {len(r)}: {r[:10]}"
        elif action == "replace":
            r = re.sub(pattern, replacement, text, flags=flags)
            return f"Replaced. Result ({len(r)} chars): {r[:500]}"
        elif action == "validate":
            re.compile(pattern, flags)
            return "✅ Valid regex"
        else:
            return f"Unknown action: {action}"
    except re.error as e:
        return f"Regex error: {e}"
