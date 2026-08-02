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
    # NiceGUI's default page wrapper has its own padding/max-width, which is what
    # clipped the hero (a fixed-width dark strip with blank space beside it,
    # cutting off the first feature card). Strip it here rather than fight it
    # with a vw/negative-margin "breakout" hack, which is what caused the bug.
    ui.query(".nicegui-content").classes("p-0 gap-0")
    ui.html(HERO_HTML, sanitize=False)
    ui.add_body_html(HERO_SCRIPT)


ui.run_with(app, title="The Guardian", mount_path="/")
