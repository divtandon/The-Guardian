from fastapi import FastAPI

from theguardian_app.routers import activity, alerts, policies

app = FastAPI(title="The Guardian")
app.include_router(activity.router)
app.include_router(alerts.router)
app.include_router(policies.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
