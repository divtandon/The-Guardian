from fastapi import FastAPI
from nicegui import ui

from theguardian_app.routers import activity, alerts, policies
from theguardian_app.ui import activity_page, alerts_page, policy_page, scan_test_page  # noqa: F401
from theguardian_app.ui.landing import HERO_HTML, HERO_SCRIPT
from theguardian_app.ui.theme import apply_theme

app = FastAPI(title="The Guardian")
app.include_router(activity.router)
app.include_router(alerts.router)
app.include_router(policies.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@ui.page("/")
def home() -> None:
    apply_theme()
    ui.html(HERO_HTML, sanitize=False)
    ui.add_body_html(HERO_SCRIPT)


ui.run_with(app, title="The Guardian", mount_path="/")
