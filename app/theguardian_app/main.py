"""The dashboard service: a REST API, plus static pages that are its only client."""

from __future__ import annotations

import asyncio
import logging
import tempfile
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from theguardian_app import __version__, access, db
from theguardian_app.demo_data import build_demo
from theguardian_app.routers import activity, alerts, policies, scanning, session

STATIC = Path(__file__).parent / "static"
DEMO_REFRESH_SECONDS = 6 * 60 * 60

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self';"
        " img-src 'self'; connect-src 'self'; form-action 'self'; base-uri 'none';"
        " frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
}

logger = logging.getLogger("theguardian.app")


def _load_demo() -> None:
    folder = Path(tempfile.mkdtemp(prefix="guardian-demo-"))
    db.DEFAULT_DB_PATH, policies.DEFAULT_POLICY_PATH = build_demo(folder)


async def _keep_demo_fresh() -> None:
    """The demo shows "the last 24 hours", so it is rebuilt before it goes stale."""
    while True:
        await asyncio.sleep(DEMO_REFRESH_SECONDS)
        try:
            await asyncio.to_thread(_load_demo)
        except Exception:
            logger.exception("couldn't rebuild the demo data; keeping the old set")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if access.mode() != "demo":
        yield
        return
    await asyncio.to_thread(_load_demo)
    refresher = asyncio.create_task(_keep_demo_fresh())
    yield
    refresher.cancel()


app = FastAPI(title="The Guardian", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None)


@app.middleware("http")
async def guard(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = access.refuse(request) or await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    else:
        response.headers["Cache-Control"] = "no-cache"  # revalidate, so updates show up
    return response


for module in (session, activity, alerts, policies, scanning):
    app.include_router(module.router)


@app.api_route("/api/health", methods=["GET", "HEAD"])
def health() -> dict[str, str]:
    return {"status": "ok"}


def _page(name: str) -> FileResponse:
    return FileResponse(STATIC / "pages" / name, media_type="text/html")


@app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
def landing() -> FileResponse:
    return _page("landing.html")


@app.api_route("/login", methods=["GET", "HEAD"], include_in_schema=False)
def login() -> FileResponse:
    return _page("login.html")


@app.api_route("/overview", methods=["GET", "HEAD"], include_in_schema=False)
@app.api_route("/activity", methods=["GET", "HEAD"], include_in_schema=False)
@app.api_route("/policies", methods=["GET", "HEAD"], include_in_schema=False)
@app.api_route("/scan-test", methods=["GET", "HEAD"], include_in_schema=False)
@app.api_route("/benchmark", methods=["GET", "HEAD"], include_in_schema=False)
def dashboard() -> FileResponse:
    """One page; app.js shows the view that matches the address."""
    return _page("app.html")


@app.get("/alerts", include_in_schema=False)
def old_alerts_page() -> RedirectResponse:
    return RedirectResponse("/activity?decision=stopped")


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.exception_handler(404)
async def not_found(request: Request, error: Exception) -> Response:
    """Programs get JSON and people get a page."""
    if request.url.path.startswith(("/api/", "/static/")):
        return JSONResponse({"detail": getattr(error, "detail", "Not Found")}, 404)
    page = FileResponse(STATIC / "pages" / "missing.html", media_type="text/html")
    page.status_code = 404
    return page
