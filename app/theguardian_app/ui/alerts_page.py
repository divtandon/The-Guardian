"""Alerts: every blocked/flagged event, with the actual reason shown — a policy
rule or the scanner's matched pattern names — not a bare status code.
"""

from __future__ import annotations

import datetime
from typing import Any

from nicegui import ui

from theguardian_app.db import fetch_alerts, get_connection

_REFRESH_SECONDS = 3.0

_COLUMNS: list[dict[str, Any]] = [
    {"name": "timestamp", "label": "Time", "field": "timestamp", "sortable": True},
    {"name": "agent_id", "label": "Agent", "field": "agent_id"},
    {"name": "tool_name", "label": "Tool", "field": "tool_name"},
    {"name": "decision", "label": "Decision", "field": "decision", "sortable": True},
    {"name": "risk_score", "label": "Risk", "field": "risk_score", "sortable": True},
    {"name": "reason", "label": "Reason", "field": "reason"},
]


def _format_row(row: dict[str, Any]) -> dict[str, Any]:
    row = dict(row)
    local_time = datetime.datetime.fromtimestamp(row["timestamp"], tz=datetime.UTC).astimezone()
    row["timestamp"] = local_time.strftime("%H:%M:%S")
    return row


@ui.page("/alerts")
def alerts_page() -> None:
    ui.label("Alerts").classes("text-2xl font-bold")
    ui.label("Everything the gateway blocked or flagged, most recent first.").classes(
        "text-gray-500"
    )

    table = ui.table(rows=[], columns=_COLUMNS, row_key="id", pagination=15).classes("w-full")

    def refresh() -> None:
        conn = get_connection()
        try:
            rows = fetch_alerts(conn, limit=200)
        finally:
            conn.close()
        table.rows = [_format_row(row) for row in rows]
        table.update()

    refresh()
    ui.timer(_REFRESH_SECONDS, refresh)
