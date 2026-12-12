"""GET /api/activity — paginated audit log. GET /api/activity/stream — a live feed
over Server-Sent Events, so the dashboard's activity table updates without a
full-page poll from the browser.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from theguardian.audit import AuditLogger

from theguardian_app import db
from theguardian_app.db import (
    fetch_activity,
    fetch_agents,
    fetch_overview,
    fetch_summary,
    get_connection,
)

router = APIRouter(prefix="/api/activity", tags=["activity"])

_POLL_INTERVAL_SECONDS = 1.0


@router.get("")
def list_activity(
    agent_id: str | None = None,
    decision: str | None = Query(default=None, pattern="^(allowed|blocked|flagged|stopped)$"),
    search: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    conn = get_connection()
    try:
        rows = fetch_activity(
            conn, agent_id=agent_id, decision=decision, search=search, limit=limit, offset=offset
        )
    finally:
        conn.close()
    return {"items": rows, "limit": limit, "offset": offset}


@router.get("/summary")
def activity_summary() -> dict[str, Any]:
    conn = get_connection()
    try:
        return fetch_summary(conn)
    finally:
        conn.close()


@router.get("/overview")
def activity_overview(hours: int = Query(default=24, ge=1, le=24 * 30)) -> dict[str, Any]:
    conn = get_connection()
    try:
        return fetch_overview(conn, hours=hours)
    finally:
        conn.close()


@router.get("/agents")
def activity_agents() -> dict[str, Any]:
    conn = get_connection()
    try:
        return {"items": fetch_agents(conn)}
    finally:
        conn.close()


@router.get("/verify")
def verify_log() -> dict[str, Any]:
    """Recompute the hash chain, so an edited or trimmed log is noticed."""
    log = AuditLogger(db.DEFAULT_DB_PATH)
    try:
        check = log.verify()
    finally:
        log.close()
    return {"ok": check.ok, "entries": check.entries, "broken_at": check.broken_at}


@router.get("/stream")
async def stream_activity() -> StreamingResponse:
    async def event_generator() -> AsyncIterator[str]:
        conn = get_connection()
        try:
            latest = fetch_activity(conn, limit=1)
            last_seen_id = latest[0]["id"] if latest else 0
            while True:
                rows = fetch_activity(conn, limit=50)
                new_rows = [row for row in rows if row["id"] > last_seen_id]
                for row in reversed(new_rows):  # oldest first
                    last_seen_id = max(last_seen_id, row["id"])
                    yield f"data: {json.dumps(row)}\n\n"
                await asyncio.sleep(_POLL_INTERVAL_SECONDS)
        finally:
            conn.close()

    return StreamingResponse(event_generator(), media_type="text/event-stream")
