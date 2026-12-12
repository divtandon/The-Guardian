from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from theguardian_app import access, db
from theguardian_app.main import app
from theguardian_app.routers import policies


def browser(host: str = "127.0.0.1", **options: object) -> TestClient:
    """A client that behaves like the dashboard's own pages, opened from `host`."""
    return TestClient(
        app,
        base_url="http://127.0.0.1",
        client=(host, 5000),
        headers={"X-Guardian": "1"},
        **options,  # type: ignore[arg-type]
    )


@pytest.fixture(autouse=True)
def clean_slate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GUARDIAN_DEMO", raising=False)
    monkeypatch.delenv("GUARDIAN_ADMIN_TOKEN", raising=False)
    monkeypatch.setattr(db, "DEFAULT_DB_PATH", tmp_path / "audit.db")
    monkeypatch.setattr(policies, "DEFAULT_POLICY_PATH", tmp_path / "policy.yaml")
    access._recent_failures.clear()


@pytest.fixture
def client() -> TestClient:
    return browser()
