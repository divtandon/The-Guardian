from fastapi import FastAPI

app = FastAPI(title="The Guardian")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
