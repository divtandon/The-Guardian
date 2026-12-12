"""Who may use the dashboard.

Three modes, chosen by environment variables and never by guesswork:

- demo      GUARDIAN_DEMO=1. Public and read-only, filled with staged sample data.
- password  GUARDIAN_ADMIN_TOKEN is set. Data needs a signed-in session.
- local     Neither is set. Only this machine can connect, so first use needs no setup
            but a dashboard put on a network by accident isn't open to everyone.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import os
import time
from collections import deque
from typing import Literal

from fastapi import Request
from fastapi.responses import JSONResponse

Mode = Literal["demo", "password", "local"]

SESSION_COOKIE = "guardian_session"
SESSION_SECONDS = 12 * 60 * 60
# a page on another site can't add a custom header without this server's permission,
# which it never gives, so requiring one stops cross-site request forgery
CHANGE_HEADER = "x-guardian"
MAX_BODY_BYTES = 256_000

# usable without signing in: they hold no customer data and change nothing
_OPEN_PATHS = {
    "/api/health",
    "/api/session",
    "/api/login",
    "/api/logout",
    "/api/scan",
    "/api/examples",
    "/api/benchmark",
}
# posts a demo visitor may make: one only asks, the other adds from a fixed list, up to a cap
_DEMO_PATHS = {"/api/policies/test", "/api/companies/analyze"}
_LOOPBACK_NAMES = {"localhost", "127.0.0.1", "[::1]"}
_recent_failures: deque[float] = deque(maxlen=10)


def mode() -> Mode:
    if os.environ.get("GUARDIAN_DEMO") == "1":
        return "demo"
    return "password" if os.environ.get("GUARDIAN_ADMIN_TOKEN") else "local"


def _sign(expires: int) -> str:
    secret = os.environ.get("GUARDIAN_ADMIN_TOKEN", "")
    key = hashlib.sha256(f"guardian-session:{secret}".encode()).digest()
    return hmac.new(key, str(expires).encode(), hashlib.sha256).hexdigest()


def new_session() -> str:
    """A signed expiry time. Changing the admin token ends every session."""
    expires = int(time.time()) + SESSION_SECONDS
    return f"{expires}.{_sign(expires)}"


def session_is_valid(cookie: str | None) -> bool:
    expires, _, signature = (cookie or "").partition(".")
    if not expires.isascii() or not expires.isdigit() or int(expires) < time.time():
        return False
    return hmac.compare_digest(signature, _sign(int(expires)))


def password_is_right(attempt: str) -> bool:
    expected = os.environ.get("GUARDIAN_ADMIN_TOKEN", "")
    right = bool(expected) and hmac.compare_digest(attempt.encode(), expected.encode())
    if not right:
        _recent_failures.append(time.monotonic())
    return right


def too_many_failures() -> bool:
    """Ten wrong passwords within a minute, from anyone, pauses sign-in."""
    full = len(_recent_failures) == _recent_failures.maxlen
    return full and time.monotonic() - _recent_failures[0] < 60


def _is_this_machine(request: Request) -> bool:
    try:
        from_here = ipaddress.ip_address(request.client.host if request.client else "").is_loopback
    except ValueError:
        return False
    # the name check stops a web page from reaching in through a DNS name it controls
    return from_here and request.headers.get("host", "").rsplit(":", 1)[0] in _LOOPBACK_NAMES


def refuse(request: Request) -> JSONResponse | None:
    """The response to send instead of handling this request, or None to go ahead."""
    current = mode()
    if current == "local" and not _is_this_machine(request):
        return JSONResponse(
            {"detail": "Set GUARDIAN_ADMIN_TOKEN to use the dashboard from another machine."}, 403
        )
    path = request.url.path
    if not path.startswith("/api/"):
        return None
    changes_something = request.method not in ("GET", "HEAD", "OPTIONS")
    length = request.headers.get("content-length", "")
    if "transfer-encoding" in request.headers:  # a body that doesn't say how big it is
        return JSONResponse({"detail": "Content-Length is required."}, 411)
    if length.isdigit() and int(length) > MAX_BODY_BYTES:
        return JSONResponse({"detail": "That's too large."}, 413)
    if changes_something and CHANGE_HEADER not in request.headers:
        return JSONResponse({"detail": f"Missing {CHANGE_HEADER} header."}, 403)
    if path in _OPEN_PATHS:
        return None
    if current == "demo" and changes_something and path not in _DEMO_PATHS:
        return JSONResponse({"detail": "This public demo is read-only."}, 403)
    if current == "password" and not session_is_valid(request.cookies.get(SESSION_COOKIE)):
        return JSONResponse({"detail": "Sign in to continue."}, 401)
    return None
