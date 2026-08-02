"""Batch fix remaining ruff warnings."""
import pathlib

base = pathlib.Path("D:/HuaweiMoveData/Users/86139/Documents/lingxi-claw/20260725-21-51-00-586/glean-chwah-fresh")

# ── knowledge_distiller.py ──
p = base / "gleanchwah/skills/builtin/knowledge_distiller.py"
c = p.read_text(encoding="utf-8")
c = c.replace(
    '    if language == "zh":\n        sentences = re.split(r"[。！？\\n]+", text)\n    else:\n        sentences = re.split(r"[.!?]+", text)',
    '    sentences = re.split(r"[。！？\\n]+", text) if language == "zh" else re.split(r"[.!?]+", text)',
)
c = c.replace(
    '{"cause": c[:50], "effect": e[:50]} for c, e in zip(causes[:5], effects[:5])',
    '{"cause": c[:50], "effect": e[:50]} for c, e in zip(causes[:5], effects[:5], strict=False)',
)
c = c.replace(
    '    # First analyze, then distill\n    analysis_args = {"text": "\\n\\n".join(texts) if texts else args.get("text", "")}\n    distilled = _distill_knowledge(args)\n\n    # Build profile structure',
    '    # Build profile structure',
)
p.write_text(c, encoding="utf-8")
print("Fixed knowledge_distiller.py")

# ── marketing_analyzer.py ──
p = base / "gleanchwah/skills/builtin/marketing_analyzer.py"
c = p.read_text(encoding="utf-8")
c = c.replace("    cumulative = 100.0\n", "")
p.write_text(c, encoding="utf-8")
print("Fixed marketing_analyzer.py")

# ── security_audit.py ──
p = base / "gleanchwah/skills/builtin/security_audit.py"
c = p.read_text(encoding="utf-8")
c = c.replace("        operator = match.group(2).strip()\n", "")
c = c.replace("for a, b in zip(parts1, parts2):", "for a, b in zip(parts1, parts2, strict=False):")
p.write_text(c, encoding="utf-8")
print("Fixed security_audit.py")

# ── system_debugger.py ──
p = base / "gleanchwah/skills/builtin/system_debugger.py"
c = p.read_text(encoding="utf-8")
c = c.replace(
    "            if isinstance(node, ast.Call):\n                if isinstance(node.func, ast.Name) and node.func.id == \"len\":",
    "            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == \"len\":",
)
p.write_text(c, encoding="utf-8")
print("Fixed system_debugger.py")

# ── test_runner.py ──
p = base / "gleanchwah/skills/builtin/test_runner.py"
c = p.read_text(encoding="utf-8")
c = c.replace(
    "    if path.is_file():\n        py_files = [path]\n    else:\n        py_files = sorted(path.rglob(pattern))",
    "    py_files = [path] if path.is_file() else sorted(path.rglob(pattern))",
)
p.write_text(c, encoding="utf-8")
print("Fixed test_runner.py")

print("All fixes applied!")
