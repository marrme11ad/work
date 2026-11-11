"""Development only. Prints one line for every new UI note the user sends with "Send to Claude".

Claude runs this as a background watch while a chat is open, so a note pressed in the app reaches the chat
within a second:  python3 -I frontend/dev/watch_ui_notes.py frontend/ui-notes.json
It only reads that file.
"""
import json
import sys
import time

path = sys.argv[1]
seen = set()
while True:
    try:
        with open(path, encoding="utf-8") as f:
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
