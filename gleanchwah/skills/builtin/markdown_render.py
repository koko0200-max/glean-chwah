"""markdown_render - Render markdown to HTML"""

skill_meta = {
    "name": "markdown_render",
    "description": "Render markdown to HTML with syntax highlighting",
    "category": "doc",
    "version": "1.0.0",
}
import html  # noqa: E402


async def execute(args: dict, context: dict) -> str:
    action = args.get("action", "render")
    text = args.get("text", "")
    file_path = args.get("path", "")
    try:
        text = _load_text(text, file_path)
        if isinstance(text, str) and (
            text.startswith("File not found") or text.startswith("Error")
        ):
            return text
        result = _render_html(text)
        if action == "preview":
            return result[:2000] + "..." if len(result) > 2000 else result
        return result
    except Exception as e:
        return f"Render error: {e}"


def _load_text(text: str, file_path: str) -> str:
    if file_path:
        import os

        if os.path.exists(file_path):
            text = open(file_path).read()  # noqa: SIM115
        else:
            return f"File not found: {file_path}"
    if not text:
        return "Error: no text provided"
    return text


def _render_html(text: str) -> str:
    lines = text.split("\n")
    in_code = False
    code_lang = ""
    code_lines: list[str] = []
    html_parts = [_HTML_HEAD]
    for line in lines:
        if line.startswith("```"):
            if in_code:
                html_parts.append(
                    f"<pre><code class='language-{code_lang}'>{html.escape(chr(10).join(code_lines))}</code></pre>"
                )
                code_lines = []
                in_code = False
                code_lang = ""
            else:
                in_code = True
                code_lang = line[3:].strip()
            continue
        if in_code:
            code_lines.append(line)
            continue
        html_parts.append(_render_line(line))
    if in_code:
        html_parts.append(f"<pre><code>{html.escape(chr(10).join(code_lines))}</code></pre>")
    html_parts.append("</body></html>")
    return "\n".join(html_parts)


def _render_line(line: str) -> str:
    if line.startswith("# "):
        return f"<h1>{line[2:]}</h1>"
    if line.startswith("## "):
        return f"<h2>{line[3:]}</h2>"
    if line.startswith("### "):
        return f"<h3>{line[4:]}</h3>"
    if line.startswith("- "):
        return f"<li>{line[2:]}</li>"
    if line.startswith("> "):
        return f"<blockquote>{line[2:]}</blockquote>"
    if line.strip() == "":
        return "<br>"
    return f"<p>{line}</p>"


_HTML_HEAD = "<!DOCTYPE html><html><head><meta charset='utf-8'><style>body{font-family:sans-serif;max-width:800px;margin:auto;padding:20px;line-height:1.6}pre{background:#f4f4f4;padding:12px;border-radius:6px;overflow-x:auto}code{background:#f0f0f0;padding:2px 4px;border-radius:3px}pre code{background:none;padding:0}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ddd;padding:8px}</style></head><body>"
