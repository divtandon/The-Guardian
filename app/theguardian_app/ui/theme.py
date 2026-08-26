"""Shared visual theme: a validated status palette (good/warning/serious/critical
— fixed hex values, checked for contrast, never reused as a categorical color)
plus a consistent header/nav used by every page. Without this, five pages built
independently just look like five unrelated demos bolted together.

Dark mode throughout — matching the landing page (`landing.py`) rather than
having a light dashboard bolted onto a dark front door. Uses NiceGUI's native
`ui.dark_mode()` so Quasar-native components (tables, inputs, cards) re-theme
themselves consistently instead of being hand-patched one at a time; the hex
values below are the same dark-surface steps documented as contrast-validated
for both light and dark use.

Text colors per status were computed from actual WCAG contrast ratios, not
assumed — white text on the "warning" amber fails contrast badly (1.83:1), so
that badge (like good/serious) uses dark text; only "critical" red clears the
white-text threshold. These hold regardless of page theme since badges are
filled color chips, not text-on-surface.
"""

from __future__ import annotations

import json
from typing import Any

from nicegui import ui

HEADER_BG = "#0a0a0a"  # exact match to landing.py's hero background
PAGE_PLANE = "#0d0d0d"
SURFACE_1 = "#1a1a19"
TEXT_PRIMARY = "#ffffff"
TEXT_SECONDARY = "#c3c2b7"
TEXT_MUTED = "#898781"
BORDER = "rgba(255, 255, 255, 0.10)"

STATUS: dict[str, dict[str, str]] = {
    "good": {"bg": "#0ca30c", "text": "#0b0b0b", "icon": "check_circle"},
    "warning": {"bg": "#fab219", "text": "#0b0b0b", "icon": "warning"},
    "serious": {"bg": "#ec835a", "text": "#0b0b0b", "icon": "error"},
    "critical": {"bg": "#d03b3b", "text": "#ffffff", "icon": "block"},
}

DECISION_STATUS: dict[str, str] = {"allowed": "good", "flagged": "warning", "blocked": "critical"}

# a QTable cell slot is rendered client-side (Vue), so it can't reference the
# STATUS dict above directly — the same three hex pairs are inlined here.
# Used for any table with a "decision" column (allowed/flagged/blocked).
DECISION_BADGE_SLOT = """
<q-td :props="props">
    <q-badge :style="{
        background: props.value === 'blocked' ? '#d03b3b' : props.value === 'flagged' ? '#fab219' : '#0ca30c',
        color: props.value === 'blocked' ? '#ffffff' : '#0b0b0b',
        'font-weight': 700,
        'text-transform': 'uppercase',
        'font-size': '11px',
        padding: '4px 10px',
        'border-radius': '9999px',
    }">
        {{ props.value }}
    </q-badge>
</q-td>
"""
SCAN_ACTION_STATUS: dict[str, str] = {"pass": "good", "flag": "warning", "block": "critical"}

_NAV_ITEMS = [
    ("Activity", "/activity", "list_alt"),
    ("Alerts", "/alerts", "warning_amber"),
    ("Policy", "/policies", "policy"),
    ("Scan test", "/scan-test", "search"),
]


def apply_theme() -> None:
    """Point NiceGUI's Quasar theme at the validated palette and enable dark
    mode. Called once per page, first thing — cheap and idempotent, and it's
    what actually re-themes native components (tables, inputs, cards)."""
    ui.dark_mode(True)
    ui.colors(
        primary="#2a78d6",
        positive="#0ca30c",
        negative="#d03b3b",
        warning="#fab219",
        dark=PAGE_PLANE,
        dark_page=PAGE_PLANE,
    )
    ui.add_head_html(
        f"""
        <style>
            body {{
                background: {PAGE_PLANE};
                font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
            }}
            .q-page {{ background: {PAGE_PLANE}; }}
        </style>
        """,
        shared=True,
    )


def page_header(active: str) -> None:
    """Dark header bar with the wordmark and nav, rendered at the top of every page."""
    with ui.header().classes("items-center justify-between px-6 py-2").style(
        f"background: {HEADER_BG};"
    ):
        ui.link("The Guardian", "/").classes("text-xl font-bold no-underline").style(
            "color: white;"
        )
        with ui.row().classes("gap-1"):
            for label, target, icon in _NAV_ITEMS:
                bg = "rgba(255,255,255,0.15)" if target == active else "transparent"
                with (
                    ui.link(target=target).classes("no-underline"),
                    ui.row()
                    .classes("items-center gap-1 px-3 py-1 rounded")
                    .style(f"background: {bg};"),
                ):
                    ui.icon(icon, size="18px").style("color: white;")
                    ui.label(label).classes("text-sm font-medium").style("color: white;")


def status_badge(status: str, label: str) -> None:
    """An icon + colored label pill. Status is never carried by color alone."""
    colors = STATUS[status]
    with ui.row().classes("items-center gap-1 rounded-full px-3 py-1").style(
        f"background: {colors['bg']}; color: {colors['text']}; width: fit-content;"
    ):
        ui.icon(colors["icon"], size="16px").style(f"color: {colors['text']};")
        ui.label(label.upper()).classes("text-xs font-bold")


def explainer(title: str, body: str) -> None:
    """A plain-language 'what is this page and why does it matter' card. Every
    dashboard page opens with one — the point of the dashboard is defeated if
    only someone who already knows what 'prompt injection' means can use it."""
    with (
        ui.card()
        .classes("w-full mb-2")
        .style(
            "background: rgba(42,120,214,0.08); "
            "border: 1px solid rgba(42,120,214,0.35); box-shadow: none;"
        ), ui.row().classes("items-start gap-3 flex-nowrap")
    ):
        ui.icon("lightbulb", size="22px").style("color: #5b9de6; margin-top: 2px; flex-shrink: 0;")
        with ui.column().classes("gap-1"):
            ui.label(title).classes("text-sm font-bold").style(f"color: {TEXT_PRIMARY};")
            ui.label(body).classes("text-sm").style(
                f"color: {TEXT_SECONDARY}; line-height: 1.6;"
            )


def show_row_detail(row: dict[str, Any]) -> None:
    """Full decision receipt for one activity/alert row, opened on click — the
    table row shows a one-line reason, this shows everything behind it: raw
    request params, latency, and the full (not just HH:MM:SS) timestamp."""
    status = DECISION_STATUS.get(row.get("decision", ""), "good")
    with ui.dialog() as dialog, ui.card().classes("w-full max-w-lg gap-3").style(
        f"background: {SURFACE_1}; border: 1px solid {BORDER};"
    ):
        with ui.row().classes("items-center justify-between w-full"):
            status_badge(status, str(row.get("decision", "")))
            ui.label(f"risk score: {row.get('risk_score', 0):.2f}").style(
                f"color: {TEXT_MUTED};"
            )

        ui.separator()

        for label, value in (
            ("Agent", row.get("agent_id", "")),
            ("Server", row.get("server_name", "")),
            ("Tool", row.get("tool_name", "")),
            ("Time", row.get("timestamp_full") or row.get("timestamp", "")),
            ("Latency", f"{row.get('latency_ms', 0)} ms"),
        ):
            with ui.row().classes("gap-2"):
                ui.label(f"{label}:").classes("text-sm font-semibold").style(
                    f"color: {TEXT_MUTED}; width: 80px;"
                )
                ui.label(str(value)).classes("text-sm").style(f"color: {TEXT_PRIMARY};")

        ui.label("Reason").classes("text-sm font-semibold mt-1").style(f"color: {TEXT_MUTED};")
        ui.label(str(row.get("reason", ""))).classes("text-sm").style(
            f"color: {TEXT_PRIMARY}; line-height: 1.5;"
        )

        params_raw = row.get("params_redacted")
        if params_raw:
            try:
                pretty = json.dumps(json.loads(params_raw), indent=2)
            except (TypeError, ValueError):
                pretty = str(params_raw)
            ui.label("Request params").classes("text-sm font-semibold mt-1").style(
                f"color: {TEXT_MUTED};"
            )
            ui.code(pretty).classes("w-full")

        ui.button("Close", on_click=dialog.close).props("flat").classes("self-end")
    dialog.open()


def stat_tile(label: str, value: str, sublabel: str = "") -> ui.label:
    """Returns the value label so callers can update `.text` on refresh."""
    with (
        ui.card()
        .classes("px-5 py-4")
        .style(f"background: {SURFACE_1}; border: 1px solid {BORDER}; box-shadow: none;")
    ):
        ui.label(label).classes("text-xs font-medium uppercase").style(
            f"color: {TEXT_MUTED}; letter-spacing: 0.05em;"
        )
        value_label = ui.label(value).classes("text-3xl font-bold").style(
            f"color: {TEXT_PRIMARY}; font-variant-numeric: tabular-nums;"
        )
        if sublabel:
            ui.label(sublabel).classes("text-xs").style(f"color: {TEXT_SECONDARY};")
        return value_label
