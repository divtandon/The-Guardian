"""Live activity feed: recent audit log entries plus a summary panel (block rate,
top denied tools) computed with real SQL aggregation — see `theguardian_app/db.py`.
"""

from __future__ import annotations

import datetime
from typing import Any

from nicegui import ui

# same lightweight cross-package exception scan_test_page.py already documents:
# audit.py and policy.py have zero mcp dependency (stdlib + pydantic only), so
# this doesn't pull the heavy gateway SDK into the app image
from theguardian.audit import AuditLogger, Decision
from theguardian.policy import PolicyEngine
from theguardian.scanner import scan

from theguardian_app.company_data import COMPANIES
from theguardian_app.db import fetch_activity, fetch_summary, get_connection
from theguardian_app.ui.theme import (
    BORDER,
    DECISION_BADGE_SLOT,
    DECISION_STATUS,
    SURFACE_1,
    TEXT_MUTED,
    TEXT_PRIMARY,
    apply_theme,
    explainer,
    page_header,
    show_row_detail,
    stat_tile,
    status_badge,
)

_ANALYSIS_AGENT_ID = "research-agent"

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
    row["timestamp_full"] = local_time.strftime("%Y-%m-%d %H:%M:%S")
    row["timestamp"] = local_time.strftime("%H:%M:%S")
    return row


@ui.page("/activity")
def activity_page() -> None:
    apply_theme()
    page_header("/activity")

    # zero mcp dependency (see the import comment above), so this is cheap to
    # spin up per page load, matching the pattern get_connection() already uses
    policy_engine = PolicyEngine()
    audit_logger = AuditLogger()

    with ui.column().classes("max-w-6xl mx-auto px-6 py-8 gap-4 w-full"):
        ui.label("Activity").classes("text-2xl font-bold").style(f"color: {TEXT_PRIMARY};")
        ui.label("Every tool call The Guardian has proxied, most recent first.").style(
            f"color: {TEXT_MUTED};"
        )

        explainer(
            "What am I looking at?",
            "Think of this as a security guard's logbook. Every time an AI agent tries to "
            "use a tool (read a file, search the web, fetch a document), it gets written "
            "down here, whether it was let through, blocked outright, or flagged as "
            "suspicious. 'Calls logged' is the total number of attempts. 'Blocked' means "
            "The Guardian said no. 'Flagged' means it was let through but marked for "
            "someone to double-check. The sample data below mixes real, public, "
            "open-source text (MIT-licensed READMEs/changelogs from Microsoft, Stripe, "
            "and Meta) with a few staged attack attempts, so you can see a normal day and "
            "a real attack side by side. Run `python demo/seed_sample_data.py` to "
            "regenerate it.",
        )

        with (
            ui.card()
            .classes("w-full")
            .style(f"background: {SURFACE_1}; border: 1px solid {BORDER}; box-shadow: none;")
        ):
            ui.label("Analyze a real company's public data").classes(
                "text-sm font-semibold mb-1"
            ).style(f"color: {TEXT_PRIMARY};")
            ui.label(
                "Pick a company below and run its real, public README through The "
                "Guardian's actual policy engine and scanner, live. Search by typing, "
                "or use the dropdown."
            ).classes("text-xs mb-2").style(f"color: {TEXT_MUTED};")

            with ui.row().classes("gap-2 items-end flex-wrap"):
                company_select = ui.select(
                    options=list(COMPANIES.keys()),
                    value=next(iter(COMPANIES)),
                    with_input=True,
                    label="Company",
                ).classes("w-72").props("outlined dense")
                analyze_button = ui.button("Analyze").props("color=primary")

            analysis_result = ui.column().classes("gap-1 mt-3")

        with ui.row().classes("gap-4 w-full"):
            total_value = stat_tile("Calls logged", "0")
            block_value = stat_tile("Blocked", "0%")
            flag_value = stat_tile("Flagged", "0%")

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
                rows = fetch_activity(conn, limit=200)
                summary = fetch_summary(conn)
            finally:
                conn.close()

            table.rows = [_format_row(row) for row in rows]
            table.update()
            total_value.text = str(summary["total_calls"])
            block_value.text = f"{summary['block_rate']:.0%}"
            flag_value.text = f"{summary['flag_rate']:.0%}"

        def run_analysis() -> None:
            company = COMPANIES[company_select.value]
            policy_decision = policy_engine.is_allowed(
                _ANALYSIS_AGENT_ID,
                "filesystem",
                "fetch_document",
                {"document_id": f"{company['repo']} {company['file']}"},
            )

            decision: Decision
            if not policy_decision.allowed:
                decision, risk_score, reason = "blocked", 0.0, policy_decision.reason
            else:
                scan_result = scan(company["text"])
                if scan_result.action == "block":
                    decision = "blocked"
                elif scan_result.action == "flag":
                    decision = "flagged"
                else:
                    decision = "allowed"
                risk_score = scan_result.risk_score
                reason = (
                    f"response {scan_result.action}ged by scanner: "
                    f"{', '.join(scan_result.matched_patterns)}"
                    if scan_result.matched_patterns
                    else "allowed"
                )

            audit_logger.log(
                agent_id=_ANALYSIS_AGENT_ID,
                server_name="filesystem",
                tool_name="fetch_document",
                params={"document_id": f"{company['repo']} {company['file']}"},
                decision=decision,
                risk_score=risk_score,
                reason=reason,
                latency_ms=1,
            )

            analysis_result.clear()
            with analysis_result:
                with ui.row().classes("items-center gap-2"):
                    status_badge(DECISION_STATUS[decision], decision)
                    ui.label(f"risk score: {risk_score:.2f}").style(f"color: {TEXT_MUTED};")
                ui.label(reason).style(f"color: {TEXT_PRIMARY};")
                with ui.row().classes("items-center gap-1"):
                    ui.label("Source:").classes("text-xs").style(f"color: {TEXT_MUTED};")
                    ui.link(
                        f"{company['repo']} / {company['file']} ({company['license']})",
                        company["url"],
                        new_tab=True,
                    ).classes("text-xs").style("color: #5b9de6;")

            refresh()
            ui.notify(f"Analyzed {company_select.value}: {decision}", type="positive")

        analyze_button.on_click(run_analysis)

        refresh()
        ui.timer(_REFRESH_SECONDS, refresh)

        with ui.row().classes("gap-1 items-center flex-wrap mt-1"):
            ui.label("Default sample data sources:").classes("text-xs font-semibold").style(
                f"color: {TEXT_MUTED};"
            )
            for name, info in COMPANIES.items():
                ui.link(
                    f"{name} ({info['license']})", info["url"], new_tab=True
                ).classes("text-xs").style("color: #5b9de6;")
