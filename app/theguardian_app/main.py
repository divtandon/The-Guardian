from fastapi import FastAPI
from nicegui import ui

from theguardian_app.routers import activity, alerts, policies
from theguardian_app.ui import activity_page, alerts_page, policy_page, scan_test_page  # noqa: F401

app = FastAPI(title="The Guardian")
app.include_router(activity.router)
app.include_router(alerts.router)
app.include_router(policies.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@ui.page("/")
def home() -> None:
    ui.label("The Guardian").classes("text-3xl font-bold")
    ui.label(
        "MCP security gateway — activity, alerts, policy, and a live scan-test playground."
    ).classes("text-gray-500 mb-4")
    with ui.row().classes("gap-4"):
        ui.link("Activity", "/activity").classes("text-lg")
        ui.link("Alerts", "/alerts").classes("text-lg")
        ui.link("Policy", "/policies").classes("text-lg")
        ui.link("Scan test", "/scan-test").classes("text-lg")


ui.run_with(app, title="The Guardian", mount_path="/")
