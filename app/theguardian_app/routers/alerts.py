"""GET /api/alerts — flagged/blocked events above a risk threshold."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from theguardian_app.db import fetch_alerts, get_connection

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.get("")
def list_alerts(
    min_risk_score: float = Query(default=0.4, ge=0.0, le=1.0),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    conn = get_connection()
    try:
        rows = fetch_alerts(conn, min_risk_score=min_risk_score, limit=limit)
    finally:
        conn.close()
    return {"items": rows}
