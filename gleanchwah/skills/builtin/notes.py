"""notes - Persistent notes storage"""

skill_meta = {
    "name": "notes",
    "description": "Create, search, and manage persistent notes",
    "category": "productivity",
    "version": "1.0.0",
}

import datetime  # noqa: E402
import json  # noqa: E402
from pathlib import Path  # noqa: E402


async def execute(args: dict, context: dict) -> str:
    action = args.get("action", "list")
    title = args.get("title", "")
    content = args.get("content", "")
    query = args.get("query", "")
    data_dir = Path(context.get("data_dir", "~/.gleanchwah")) / "notes"
    data_dir.mkdir(parents=True, exist_ok=True)
    notes_file = data_dir / "notes.json"
    notes = json.loads(notes_file.read_text()) if notes_file.exists() else []
    try:
        if action == "create":
            notes.append(
                {"title": title, "content": content, "created": datetime.datetime.now().isoformat()}
            )
            notes_file.write_text(json.dumps(notes, indent=2))
            return f"✅ Note '{title}' created"
        elif action == "list":
            if not notes:
                return "No notes yet."
            lines = [f"📝 {len(notes)} notes:"]
            for n in notes[-20:]:
                lines.append(f"  • {n.get('title', 'untitled')} ({n.get('created', '')[:10]})")
            return "\n".join(lines)
        elif action == "search":
            if not query:
                return "Error: 'query' required"
            results = [
                n
                for n in notes
                if query.lower() in n.get("title", "").lower()
                or query.lower() in n.get("content", "").lower()
            ]
            if not results:
                return f"No notes matching '{query}'"
            lines = [f"Found {len(results)} notes:"]
            for n in results[:5]:
                lines.append(f"  • {n.get('title', '')}: {n.get('content', '')[:100]}")
            return "\n".join(lines)
        elif action == "delete":
            before = len(notes)
            notes = [n for n in notes if n.get("title") != title]
            notes_file.write_text(json.dumps(notes, indent=2))
            return f"✅ Deleted {before - len(notes)} note(s)"
        else:
            return f"Unknown action: {action}"
    except Exception as e:
        return f"Notes error: {e}"
