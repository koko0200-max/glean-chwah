"""calendar - Manage calendar events"""

skill_meta = {
    "name": "calendar",
    "description": "Create, list, and manage calendar events",
    "category": "productivity",
    "version": "1.0.0",
}

import datetime  # noqa: E402
import json  # noqa: E402
from pathlib import Path  # noqa: E402


async def execute(args: dict, context: dict) -> str:
    action = args.get("action", "list")
    title = args.get("title", "")
    date = args.get("date", "")
    time = args.get("time", "09:00")
    duration = int(args.get("duration", 60))
    desc = args.get("description", "")
    data_dir = Path(context.get("data_dir", "~/.gleanchwah")) / "calendar"
    data_dir.mkdir(parents=True, exist_ok=True)
    cal_file = data_dir / "events.json"
    events = json.loads(cal_file.read_text()) if cal_file.exists() else []
    try:
        if action == "create":
            dt = f"{date} {time}" if date else datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            events.append(
                {"title": title, "datetime": dt, "duration_min": duration, "description": desc}
            )
            cal_file.write_text(json.dumps(events, indent=2))
            return f"✅ Event '{title}' created at {dt}"
        elif action == "list":
            target_date = date or datetime.datetime.now().strftime("%Y-%m-%d")
            today_events = [e for e in events if e.get("datetime", "").startswith(target_date)]
            if not today_events:
                return f"No events on {target_date}"
            lines = [f"📅 Events for {target_date}"]
            for e in today_events:
                lines.append(f"  • {e['datetime']} | {e['title']} ({e.get('duration_min', 60)}min)")
            return "\n".join(lines)
        elif action == "delete":
            before = len(events)
            events = [e for e in events if e.get("title") != title]
            cal_file.write_text(json.dumps(events, indent=2))
            return f"✅ Deleted {before - len(events)} event(s) named '{title}'"
        else:
            return f"Unknown action: {action}"
    except Exception as e:
        return f"Calendar error: {e}"
