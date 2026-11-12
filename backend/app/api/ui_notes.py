"""Development only: storage for the "UI notes" tool (frontend/src/dev/UiNotes.tsx).

While someone works on the app on their own computer, they can click a part of a page and leave a note about
what should change. The notes are kept in frontend/ui-notes.json, where Claude Code reads them and marks them
done (see .claude/skills/ui-notes).

These addresses answer only when both are true, and otherwise reply 404 as if they did not exist:
- the site's public address is this computer (config.is_local_development), so never on a real deployment;
- the request comes from this computer itself (a loopback network address).
They read and write that one file and nothing else.
"""

import json
import os
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from .. import file_replace
from ..config import is_local_development

router = APIRouter(prefix="/api/dev")

NOTES_FILE = Path(
    os.environ.get("SCM_UI_NOTES_FILE", Path(__file__).resolve().parents[3] / "frontend" / "ui-notes.json")
)
LOOPBACK_ADDRESSES = frozenset({"127.0.0.1", "::1"})
MAX_NOTES = 300
MAX_ID_LENGTH = 40


def enabled(request: Request) -> bool:
    """True if this request may use the UI notes tool."""
    peer = request.client.host if request.client else None
    return is_local_development() and peer in LOOPBACK_ADDRESSES


def _require_enabled(request: Request) -> None:
    if not enabled(request):
        raise HTTPException(404, "Not found")


def _read() -> list[dict[str, Any]]:
    try:
        notes = json.loads(NOTES_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [n for n in notes if isinstance(n, dict)] if isinstance(notes, list) else []


@router.get("/ui-notes")
def list_notes(request: Request):
    _require_enabled(request)
    return _read()


@router.put("/ui-notes")
async def replace_notes(request: Request):
    """Replace the whole list (the tool sends it back after adding or deleting a note)."""
    _require_enabled(request)
    try:
        notes = json.loads(await request.body())
    except ValueError:
        raise HTTPException(400, "Not valid JSON") from None
    if not isinstance(notes, list) or len(notes) > MAX_NOTES:
        raise HTTPException(400, f"Expected a list of at most {MAX_NOTES} notes")
    for note in notes:
        if not isinstance(note, dict) or not isinstance(note.get("id"), str) or len(note["id"]) > MAX_ID_LENGTH:
            raise HTTPException(400, "Each note needs a short text id")
    temporary = NOTES_FILE.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(notes, indent=2) + "\n", encoding="utf-8")
    file_replace.replace(temporary, NOTES_FILE)  # all at once, so a reader never sees half a file
    return notes
