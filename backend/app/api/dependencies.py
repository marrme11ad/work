"""Request dependencies: who is signed in, what their role allows, and the session cookie."""

from typing import Annotated

from fastapi import Depends, HTTPException, Path, Request, Response

from ..accounts import users
from ..config import SESSION_COOKIE, SESSION_DAYS, is_https
from ..database import preview_db_path, use_org, use_path
from ..security import rate_limiting

# A database row ID taken from the address. The range keeps absurd numbers out of the database layer.
RowId = Annotated[int, Path(ge=1, le=2_147_483_647)]
# A one-time or unsubscribe token taken from the address
Token = Annotated[str, Path(min_length=8, max_length=200)]


async def current_user(request: Request) -> dict:
    """The signed-in user. Also selects that user's organization database for the rest of the request."""
    # async on purpose: the org context variable set here must be visible to the (threadpool) endpoint
    token = request.cookies.get(SESSION_COOKIE)
    user = users.user_for_session(token) if token else None
    if not user:
        if token:  # a cookie we don't recognise: fine now and then (an expired session), not in bulk
            rate_limiting.unknown_sessions_per_address.check(rate_limiting.client_address(request))
        raise HTTPException(401, "Please sign in")
    rate_limiting.api_calls_per_user.check(str(user["id"]))  # a ceiling no person reaches by clicking
    use_org(user["org_id"])
    if request.headers.get(PREVIEW_HEADER) == "1" and user["role"] == "admin":
        _use_import_preview(request, user)
    return user


PREVIEW_HEADER = "x-import-preview"


def _use_import_preview(request: Request, user: dict) -> None:
    """While an administrator looks around the app on the demo of an import, their requests read the demo copy of
    the data. It is read-only: anything that would change data is refused, so the demo can't be changed by
    accident and the real data is never touched. Other people keep seeing the real data."""
    if request.url.path.startswith("/api/import"):  # accepting or rejecting works on the real data
        return
    if request.method not in ("GET", "HEAD"):
        raise HTTPException(403, "This is a read-only preview of the import. Accept or reject the import first.")
    path = preview_db_path(user["org_id"])
    if not path.exists():
        raise HTTPException(409, "The preview is no longer available.")
    use_path(path)


def require(*roles: str):
    """Dependency that lets the request through only if the signed-in user has one of `roles`."""

    async def check(user: dict = Depends(current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(403, f"This action needs the {' or '.join(roles)} role")
        return user

    return check


async def no_demo(user: dict = Depends(current_user)) -> dict:
    """For features that email people, take payment, invite members or upload files: off in the demo."""
    if user.get("is_demo"):
        raise HTTPException(403, "That isn't available in the demo. Create a free account to use it.")
    return user


def set_session_cookie(response: Response, token: str, max_age: int = SESSION_DAYS * 86400) -> None:
    """The session cookie can't be read by page scripts (httponly), isn't sent on requests started by other
    sites (samesite) and, on an HTTPS site, is only ever sent over HTTPS (secure)."""
    response.set_cookie(
        SESSION_COOKIE, token, max_age=max_age, httponly=True, samesite="lax", secure=is_https(), path="/"
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")
