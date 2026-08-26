"""Alerts: every blocked/flagged event, with the actual reason shown — a policy
rule or the scanner's matched pattern names — not a bare status code.
"""

from __future__ import annotations

import datetime
from typing import Any

from nicegui import ui

from theguardian_app.db import fetch_alerts, get_connection
from theguardian_app.ui.theme import (
    BORDER,
    DECISION_BADGE_SLOT,
    SURFACE_1,
    TEXT_MUTED,
    TEXT_PRIMARY,
    apply_theme,
    explainer,
    page_header,
    show_row_detail,
)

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
    row["timestamp_full"] = local_time.strftime("%Y-%m-%d %H:%M:%S")
    row["timestamp"] = local_time.strftime("%H:%M:%S")
    return row


@ui.page("/alerts")
def alerts_page() -> None:
    apply_theme()
    page_header("/alerts")

    with ui.column().classes("max-w-6xl mx-auto px-6 py-8 gap-4 w-full"):
        ui.label("Alerts").classes("text-2xl font-bold").style(f"color: {TEXT_PRIMARY};")
        ui.label("Everything the gateway blocked or flagged, most recent first.").style(
            f"color: {TEXT_MUTED};"
        )

        explainer(
            "What am I looking at?",
            "This is the short list: only the moments The Guardian actually stepped in, "
            "either refusing a request outright or flagging one as suspicious for a human "
            "to review. An empty page here is good news: it means nothing dangerous has "
            "happened. Each row explains why in plain English (e.g. 'this agent isn't on "
            "the approved list' or 'this response tried to make the AI ignore its "
            "instructions') instead of just an error code.",
        )

        ui.label("Click any row to see the full decision receipt.").classes("text-xs").style(
            f"color: {TEXT_MUTED};"
        )

        with (
            ui.card()
            .classes("w-full p-0")
            .style(f"background: {SURFACE_1}; border: 1px solid {BORDER}; box-shadow: none;")
        ):
            table = ui.table(rows=[], columns=_COLUMNS, row_key="id", pagination=15).classes(
                "w-full cursor-pointer"
            )
            table.add_slot("body-cell-decision", DECISION_BADGE_SLOT)
            table.on("rowClick", lambda e: show_row_detail(e.args[1]))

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
