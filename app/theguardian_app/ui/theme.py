"""Shared visual theme: a validated status palette (good/warning/serious/critical
— fixed hex values, checked for contrast, never reused as a categorical color)
plus a consistent header/nav used by every page. Without this, five pages built
independently just look like five unrelated demos bolted together.

Text colors per status were computed from actual WCAG contrast ratios, not
assumed — white text on the "warning" amber fails contrast badly (1.83:1), so
that badge (like good/serious) uses dark text; only "critical" red clears the
white-text threshold.
"""

from __future__ import annotations

from nicegui import ui

PAGE_PLANE = "#f9f9f7"
SURFACE_1 = "#fcfcfb"
TEXT_PRIMARY = "#0b0b0b"
TEXT_SECONDARY = "#52514e"
TEXT_MUTED = "#898781"
BORDER = "rgba(11, 11, 11, 0.10)"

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
    """Point NiceGUI's Quasar theme at the validated palette. Called once at
    module level in main.py, before `ui.run_with(...)` — not per-page."""
    ui.colors(primary="#2a78d6", positive="#0ca30c", negative="#d03b3b", warning="#fab219")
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
        f"background: {TEXT_PRIMARY};"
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
