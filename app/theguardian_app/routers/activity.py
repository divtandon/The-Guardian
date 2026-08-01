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

from theguardian_app.db import fetch_activity, fetch_summary, get_connection

router = APIRouter(prefix="/api/activity", tags=["activity"])

_POLL_INTERVAL_SECONDS = 1.0


@router.get("")
def list_activity(
    agent_id: str | None = None,
    decision: str | None = Query(default=None, pattern="^(allowed|blocked|flagged)$"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    conn = get_connection()
    try:
        rows = fetch_activity(
            conn, agent_id=agent_id, decision=decision, limit=limit, offset=offset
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
