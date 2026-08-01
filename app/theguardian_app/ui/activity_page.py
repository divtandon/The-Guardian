"""Live activity feed: recent audit log entries plus a summary panel (block rate,
top denied tools) computed with real SQL aggregation — see `theguardian_app/db.py`.
"""

from __future__ import annotations

import datetime
from typing import Any

from nicegui import ui

from theguardian_app.db import fetch_activity, fetch_summary, get_connection

_REFRESH_SECONDS = 2.0

_COLUMNS: list[dict[str, Any]] = [
    {"name": "timestamp", "label": "Time", "field": "timestamp", "sortable": True},
    {"name": "agent_id", "label": "Agent", "field": "agent_id"},
    {"name": "server_name", "label": "Server", "field": "server_name"},
    {"name": "tool_name", "label": "Tool", "field": "tool_name"},
    {"name": "decision", "label": "Decision", "field": "decision", "sortable": True},
    {"name": "risk_score", "label": "Risk", "field": "risk_score"},
    {"name": "reason", "label": "Reason", "field": "reason"},
]


def _format_row(row: dict[str, Any]) -> dict[str, Any]:
    row = dict(row)
    local_time = datetime.datetime.fromtimestamp(row["timestamp"], tz=datetime.UTC).astimezone()
    row["timestamp"] = local_time.strftime("%H:%M:%S")
    return row


@ui.page("/activity")
def activity_page() -> None:
    ui.label("Activity").classes("text-2xl font-bold")
    ui.label("Every tool call The Guardian has proxied, most recent first.").classes(
        "text-gray-500"
    )

    with ui.row().classes("gap-6 my-4"):
        total_label = ui.label().classes("text-lg")
        block_rate_label = ui.label().classes("text-lg")
        flag_rate_label = ui.label().classes("text-lg")

    table = ui.table(rows=[], columns=_COLUMNS, row_key="id", pagination=15).classes("w-full")

    def refresh() -> None:
        conn = get_connection()
        try:
            rows = fetch_activity(conn, limit=200)
            summary = fetch_summary(conn)
        finally:
            conn.close()

        table.rows = [_format_row(row) for row in rows]
        table.update()
        total_label.text = f"{summary['total_calls']} calls logged"
        block_rate_label.text = f"{summary['block_rate']:.0%} blocked"
        flag_rate_label.text = f"{summary['flag_rate']:.0%} flagged"

    refresh()
    ui.timer(_REFRESH_SECONDS, refresh)
