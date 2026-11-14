"""Development only. Prints one line for every new UI note the user sends with "Send to Claude".

Claude runs this as a background watch while a chat is open, so a note pressed in the app reaches the chat
within a second:  python3 -I frontend/dev/watch_ui_notes.py
(on Windows, where python3 may be missing:  py -3 -I ...  or  python -I ...). It takes no arguments and only
reads frontend/ui-notes.json, the file the UI notes tool saves notes in, wherever it is started from.
"""
import json
import sys
import time
from pathlib import Path

# The same file backend/app/api/ui_notes.py writes. It is fixed here, so the script can't be pointed at another file.
NOTES_FILE = Path(__file__).resolve().parent.parent / "ui-notes.json"

if len(sys.argv) > 1:
    sys.exit("watch_ui_notes.py takes no arguments: it always reads frontend/ui-notes.json")

# Notes can hold any character. Windows would otherwise print through its old code page and stop at the first
# character that code page lacks, such as an emoji.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
seen = set()
while True:
    try:
        with open(NOTES_FILE, encoding="utf-8") as f:
            notes = json.load(f)
    except (OSError, ValueError):
        notes = []
    for n in notes if isinstance(notes, list) else []:
        if not isinstance(n, dict) or not n.get("send") or n.get("status") != "open":
            continue
        nid = n.get("id")
        if nid in seen:
            continue
        seen.add(nid)
        e = n.get("element") or {}
        what = ", ".join(n.get("quick") or [])
        if n.get("comment"):
            comment = " / ".join(line for line in str(n["comment"]).splitlines() if line.strip())
            what = f"{what}: {comment}" if what else comment
        print(
            f"UI note {nid} sent: \"{what}\" on #{n.get('route')} ({n.get('viewport')}, {n.get('theme')}) "
            f"<{e.get('tag')}> \"{(e.get('text') or '')[:80]}\" inside \"{e.get('context')}\"",
            flush=True,
        )
    time.sleep(1)
