"""Live activity feed: recent audit log entries plus a summary panel (block rate,
top denied tools) computed with real SQL aggregation — see `theguardian_app/db.py`.
"""

from __future__ import annotations

import datetime
from typing import Any

from nicegui import ui

from theguardian_app.db import fetch_activity, fetch_summary, get_connection
from theguardian_app.ui.theme import (
    BORDER,
    DECISION_BADGE_SLOT,
    SURFACE_1,
    TEXT_MUTED,
    TEXT_PRIMARY,
    apply_theme,
    explainer,
    page_header,
    stat_tile,
)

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
    apply_theme()
    page_header("/activity")

    with ui.column().classes("max-w-6xl mx-auto px-6 py-8 gap-4 w-full"):
        ui.label("Activity").classes("text-2xl font-bold").style(f"color: {TEXT_PRIMARY};")
        ui.label("Every tool call The Guardian has proxied, most recent first.").style(
            f"color: {TEXT_MUTED};"
        )

        explainer(
            "What am I looking at?",
            "Think of this as a security guard's logbook. Every time an AI agent tries to "
            "use a tool — read a file, search the web, fetch a document — it gets written "
            "down here, whether it was let through, blocked outright, or flagged as "
            "suspicious. 'Calls logged' is the total number of attempts. 'Blocked' means "
            "The Guardian said no. 'Flagged' means it was let through but marked for "
            "someone to double-check. The sample data below mixes real, public, "
            "open-source text (MIT-licensed READMEs/changelogs from Microsoft, Stripe, "
            "and Meta) with a few staged attack attempts, so you can see a normal day and "
            "a real attack side by side — run `python demo/seed_sample_data.py` to "
            "regenerate it.",
        )

        with ui.row().classes("gap-4 w-full"):
            total_value = stat_tile("Calls logged", "0")
            block_value = stat_tile("Blocked", "0%")
            flag_value = stat_tile("Flagged", "0%")

        with (
            ui.card()
            .classes("w-full p-0")
            .style(f"background: {SURFACE_1}; border: 1px solid {BORDER}; box-shadow: none;")
        ):
            table = ui.table(rows=[], columns=_COLUMNS, row_key="id", pagination=15).classes(
                "w-full"
            )
            table.add_slot("body-cell-decision", DECISION_BADGE_SLOT)

        def refresh() -> None:
            conn = get_connection()
            try:
                rows = fetch_activity(conn, limit=200)
                summary = fetch_summary(conn)
            finally:
                conn.close()

            table.rows = [_format_row(row) for row in rows]
            table.update()
            total_value.text = str(summary["total_calls"])
            block_value.text = f"{summary['block_rate']:.0%}"
            flag_value.text = f"{summary['flag_rate']:.0%}"

        refresh()
        ui.timer(_REFRESH_SECONDS, refresh)

        with ui.row().classes("gap-1 items-center flex-wrap mt-1"):
            ui.label("Sample data sources:").classes("text-xs font-semibold").style(
                f"color: {TEXT_MUTED};"
            )
            for label, url in [
                ("Microsoft/vscode (MIT)", "https://github.com/microsoft/vscode/blob/main/README.md"),
                (
                    "Stripe/stripe-python (MIT)",
                    "https://github.com/stripe/stripe-python/blob/master/README.md",
                ),
                (
                    "Meta/react (MIT)",
                    "https://github.com/facebook/react/blob/main/CHANGELOG.md",
                ),
            ]:
                ui.link(label, url, new_tab=True).classes("text-xs").style("color: #5b9de6;")
