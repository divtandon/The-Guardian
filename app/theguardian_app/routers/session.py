"""Signing in and out, and telling the interface which mode it's running in."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from theguardian_app import access

router = APIRouter(prefix="/api", tags=["session"])


class Login(BaseModel):
    password: str = Field(max_length=500)


@router.get("/session")
def get_session(request: Request) -> dict[str, Any]:
    mode = access.mode()
    cookie = request.cookies.get(access.SESSION_COOKIE)
    return {"mode": mode, "signed_in": mode != "password" or access.session_is_valid(cookie)}


@router.post("/login")
def login(body: Login, request: Request, response: Response) -> dict[str, bool]:
    if access.too_many_failures():
        raise HTTPException(429, "Too many wrong attempts. Wait a minute and try again.")
    if not access.password_is_right(body.password):
        raise HTTPException(401, "That password isn't right.")
    response.set_cookie(
        access.SESSION_COOKIE,
        access.new_session(),
        max_age=access.SESSION_SECONDS,
        httponly=True,
        samesite="strict",
        # behind a proxy that handles HTTPS, only this header knows the visitor used it
        secure="https" in (request.url.scheme, request.headers.get("x-forwarded-proto")),
    )
    return {"ok": True}


@router.post("/logout")
def logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(access.SESSION_COOKIE)
    return {"ok": True}
