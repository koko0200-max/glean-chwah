"""json_yaml_editor - Parse, query, and modify JSON/YAML files"""

skill_meta = {
    "name": "json_yaml_editor",
    "description": "Parse, query, and modify JSON/YAML files",
    "category": "data",
    "version": "1.0.0",
}

import json  # noqa: E402
import os  # noqa: E402


def _check_yaml() -> bool:
    """Check if PyYAML is available."""
    try:
        import yaml  # noqa: F401

        return True
    except ImportError:
        return False


def _load_yaml(text: str):
    """Lazy-load yaml and parse text."""
    import yaml

    return yaml.safe_load(text)


def _dump_yaml(data) -> str:
    """Lazy-load yaml and dump data."""
    import yaml

    return yaml.dump(data)


async def execute(args: dict, context: dict) -> str:
    action = args.get("action", "read")  # read/query/set/convert
    path = args.get("path", "")
    expr = args.get("expr", "")
    value = args.get("value", "")
    to_format = args.get("to_format", "json")
    if not path:
        return "Error: 'path' required"
    if not os.path.exists(path):
        return f"Error: file not found: {path}"
    try:
        data = _load_data_file(path)
        if isinstance(data, str):
            return data
        handler = _ACTION_HANDLERS.get(action)
        if handler is None:
            return f"❌ Unknown action: {action}"
        return handler(data, path, expr, value, to_format)
    except Exception as e:
        return f"Error: {e}"


def _load_data_file(path: str):
    text = open(path, encoding="utf-8").read()  # noqa: SIM115
    if path.endswith((".json", ".json5")):
        return json.loads(text)
    if not _check_yaml():
        return "❌ YAML support requires PyYAML. Install: pip install pyyaml"
    return _load_yaml(text)


def _action_read(data, path: str, expr: str, value, to_format: str) -> str:
    text = open(path, encoding="utf-8").read()  # noqa: SIM115
    return json.dumps(data, indent=2) if len(text) < 5000 else f"File loaded: {len(text)} bytes"


def _action_query(data, path: str, expr: str, value, to_format: str) -> str:
    parts = expr.split(".")
    val = data
    for p in parts:
        if isinstance(val, dict):
            val = val.get(p, {})
        elif isinstance(val, list) and p.isdigit():
            val = val[int(p)]
        else:
            return f"Path '{expr}' not found"
    return json.dumps(val, indent=2) if not isinstance(val, (str, int, float, bool)) else str(val)


def _action_set(data, path: str, expr: str, value, to_format: str) -> str:
    parts = expr.split(".")
    val = data
    for p in parts[:-1]:
        if p.isdigit():  # noqa: SIM108
            val = val[int(p)]
        else:
            val = val.setdefault(p, {})
    key = parts[-1]
    if key.isdigit():
        val[int(key)] = value
    else:
        val[key] = value
    out = _serialize(data, to_format)
    if isinstance(out, str) and out.startswith("❌"):
        return out
    with open(path, "w", encoding="utf-8") as f:
        f.write(out)
    return f"✅ Updated {path}"


def _action_convert(data, path: str, expr: str, value, to_format: str) -> str:
    out = _serialize(data, to_format)
    if isinstance(out, str) and out.startswith("❌"):
        return out
    out_path = os.path.splitext(path)[0] + f".{to_format}"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(out)
    return f"✅ Converted to {out_path}"


def _serialize(data, to_format: str):
    if to_format == "json":
        return json.dumps(data, indent=2)
    if not _check_yaml():
        return "❌ YAML output requires PyYAML. Install: pip install pyyaml"
    return _dump_yaml(data)


_ACTION_HANDLERS = {
    "read": _action_read,
    "query": _action_query,
    "set": _action_set,
    "convert": _action_convert,
}
