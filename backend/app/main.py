"""Application entry point: request protections, API routers, background jobs and the built frontend.

Run with:  npm start   (from the project folder; see README.md)

The protections themselves live in the security/ package. This file only switches them on, in one
place, so it is easy to see what every request passes through.
"""

import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from . import background
from .accounts import users
from .api import auth, editing, planning, public, reports, settings, signals
from .config import DEMO_MAX_IMPORT_MB, FRONTEND, MAX_IMPORT_MB, SCHEDULER_ENABLED, SESSION_COOKIE, site
from .database import DATA_DIR
from .notifications import mailer
from .security import credentials, log_safety, rate_limiting, request_guards, storage, validation

logging.basicConfig(level=logging.INFO)
storage.restrict_to_owner(DATA_DIR)  # first, before anything creates files in the data folder
credentials.load()  # stops the server with a clear message if the secrets file is unsafe
log_safety.protect_access_log()  # tokens in addresses never reach the access log


@asynccontextmanager
async def lifespan(app: FastAPI):
    log_safety.protect_access_log()  # again here, in case the web server set its logging up after the line above
    users.init()
    if SCHEDULER_ENABLED:
        background.start()
    yield


# The interactive API documentation and schema are switched off: the public doesn't need a map of the API
app = FastAPI(
    title=site()["product_name"], version="2.0.0", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
)


# ---------------------------------------------------------------- protections on every request


@app.middleware("http")
async def guard_request(request: Request, call_next):
    """Refuse forged requests, then add the browser security headers to whatever is sent back."""
    problem = request_guards.forgery_problem(request)
    if problem:
        response = JSONResponse({"detail": problem}, status_code=403)
    else:
        response = await call_next(request)
    request_guards.add_security_headers(request, response)
    return response


def _may_upload_data(scope: dict) -> bool | int:
    """Only a signed-in admin may send a large data file; in a demo, up to DEMO_MAX_IMPORT_MB."""
    token = Request(scope).cookies.get(SESSION_COOKIE)
    user = users.user_for_session(token) if token else None
    if not user or user["role"] != "admin":
        return False
    return DEMO_MAX_IMPORT_MB * 1024 * 1024 if user["is_demo"] else True


app.add_middleware(
    request_guards.RequestSizeLimit,
    may_upload=_may_upload_data,
    large_upload_paths={"/api/import": MAX_IMPORT_MB * 1024 * 1024},
)


@app.exception_handler(validation.InvalidInput)
async def invalid_input(request: Request, problem: validation.InvalidInput):
    return JSONResponse({"detail": str(problem)}, status_code=422)


@app.exception_handler(rate_limiting.TooManyAttempts)
async def too_many_attempts(request: Request, problem: rate_limiting.TooManyAttempts):
    return JSONResponse({"detail": "Too many attempts. Please wait a few minutes and try again."}, status_code=429)


@app.exception_handler(mailer.EmailNotSent)
async def email_not_sent(request: Request, problem: mailer.EmailNotSent):
    return JSONResponse({"detail": "We couldn't send the email right now. Please try again later."}, status_code=503)


# ---------------------------------------------------------------- API

for module in (planning, editing, auth, settings, public, signals, reports):
    app.include_router(module.router)


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
def api_not_found(path: str):
    raise HTTPException(404, "Not found")


# ---------------------------------------------------------------- frontend
# The built React app (frontend/dist, or frontend/dist-mobile for the phone app): static assets, the few files
# at the top of the build (the phone app's manifest, icon and service worker), and index.html for every other path.
# No other file on the server can be reached through these routes.
# The build is looked for on every visit, so building the frontend while the server runs needs no restart.
DIST = Path(__file__).resolve().parents[2] / "frontend" / ("dist-mobile" if FRONTEND == "mobile" else "dist")
TOP_LEVEL_FILE = re.compile(r"^[a-z0-9][a-z0-9_-]*\.(?:webmanifest|svg|png|js|ico)$")
FRONTEND_NOT_BUILT = (
    "The website's pages have not been built yet.\n\n"
    "In the project folder, run:  npm run setup\n"
    "(or only  npm run build  if everything else is installed), then reload this page.\n"
)

app.mount("/assets", StaticFiles(directory=DIST / "assets", check_dir=False), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str):
    if TOP_LEVEL_FILE.fullmatch(path) and (DIST / path).is_file():  # one plain name, so never outside the build
        return FileResponse(DIST / path, headers={"Cache-Control": "no-cache"})
    index = DIST / "index.html"
    if not index.exists():
        return PlainTextResponse(FRONTEND_NOT_BUILT, status_code=503)
    # The page is checked for a newer version on every visit, so a new build shows up straight away.
    # The files it loads have a fingerprint in their names, so those can still be kept by the browser.
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
