"""file_format_convert - Convert between CSV/JSON/XML/YAML formats"""

skill_meta = {
    "name": "file_format_convert",
    "description": "Convert between CSV, JSON, XML, and YAML formats",
    "category": "data",
    "version": "1.0.0",
}

import csv  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402


async def execute(args: dict, context: dict) -> str:
    _action = args.get("action", "convert")
    path = args.get("path", "")
    to_format = args.get("to_format", "json")
    text = args.get("text", "")
    if not text and not path:
        return "Error: provide 'path' or 'text'"
    try:
        text, fmt = _resolve_input(path, text, args)
        if isinstance(text, str) and text.startswith(("Error:", "Unsupported", "PyYAML")):
            return text
        data = _parse_input(text, fmt)
        if isinstance(data, str):
            return data
        result = _format_output(data, to_format)
        if isinstance(result, str) and result.startswith(("Unsupported", "CSV")):
            return result
        return _write_output(path, result, to_format)
    except Exception as e:
        return f"Conversion error: {e}"


def _resolve_input(path: str, text: str, args: dict) -> tuple[str, str]:
    if path:
        if not os.path.exists(path):
            return f"File not found: {path}", ""
        text = open(path).read()  # noqa: SIM115
        fmt = path.split(".")[-1].lower()
        return text, fmt
    return text.strip(), args.get("from_format", "json")


def _parse_input(text: str, fmt: str):
    if fmt == "json":
        return json.loads(text)
    if fmt in ("yaml", "yml"):
        try:
            import yaml

            return yaml.safe_load(text)
        except ImportError:
            return "PyYAML required. pip install pyyaml"
    if fmt == "csv":
        reader = csv.DictReader(io.StringIO(text))
        return list(reader)
    if fmt == "xml":
        from defusedxml.ElementTree import fromstring as _defused_fromstring

        root = _defused_fromstring(text)
        return {root.tag: {child.tag: child.text for child in root}}
    return f"Unsupported input format: {fmt}"


def _format_output(data, to_format: str):
    if to_format == "json":
        return json.dumps(data, indent=2, ensure_ascii=False)
    if to_format in ("yaml", "yml"):
        import yaml

        return yaml.dump(data, default_flow_style=False, allow_unicode=True)
    if to_format == "csv":
        if isinstance(data, list) and data:
            out = io.StringIO()
            writer = csv.DictWriter(out, fieldnames=data[0].keys())
            writer.writeheader()
            writer.writerows(data)
            return out.getvalue()
        return "CSV output requires list of dicts"
    if to_format == "xml":
        parts = ["<?xml version='1.0' encoding='UTF-8'?>"]
        if isinstance(data, dict):
            for k, v in data.items():
                parts.append(
                    f"<{k}>{v}</{k}>"
                    if not isinstance(v, dict)
                    else f"<{k}>...{len(v)} sub-elements</{k}>"
                )
        else:
            parts.append(str(data))
        return "\n".join(parts)
    return f"Unsupported output format: {to_format}"


def _write_output(path: str, result: str, to_format: str) -> str:
    if path:
        out_path = os.path.splitext(path)[0] + f".{to_format}"
        with open(out_path, "w") as f:
            f.write(result)
        return f"✅ Converted {path} → {out_path} ({len(result)} bytes)"
    return f"Converted result ({len(result)} chars):\n{result[:1000]}"
