from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent))
from theguardian_app import db
from theguardian_app.main import app
from theguardian_app.routers import policies


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(db, "DEFAULT_DB_PATH", tmp_path / "audit.db")
    monkeypatch.setattr(policies, "DEFAULT_POLICY_PATH", tmp_path / "policy.yaml")
    return TestClient(app)


def _seed(db_path: Path, **overrides: object) -> None:
    sys.path.insert(0, str(Path(__file__).parent.parent.parent / "gateway"))
    from theguardian.audit import AuditLogger

    logger = AuditLogger(db_path)
    entry = {
        "agent_id": "research-agent",
        "server_name": "filesystem",
        "tool_name": "read_file",
        "params": {"path": "/data/public/report.txt"},
        "decision": "allowed",
        "risk_score": 0.0,
        "reason": "allowed",
        "latency_ms": 5,
    }
    entry.update(overrides)
    logger.log(**entry)  # type: ignore[arg-type]
    logger.close()


def test_health(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"status": "ok"}


def test_activity_empty_when_no_log_exists_yet(client: TestClient) -> None:
    response = client.get("/api/activity")
    assert response.status_code == 200
    assert response.json() == {"items": [], "limit": 100, "offset": 0}


def test_activity_lists_seeded_entries(client: TestClient, tmp_path: Path) -> None:
    _seed(tmp_path / "audit.db")
    _seed(tmp_path / "audit.db", tool_name="delete_file", decision="blocked", reason="denied")

    response = client.get("/api/activity")
    items = response.json()["items"]
    assert len(items) == 2
    assert items[0]["tool_name"] == "delete_file"  # most recent first


def test_activity_filters_by_decision(client: TestClient, tmp_path: Path) -> None:
    _seed(tmp_path / "audit.db")
    _seed(tmp_path / "audit.db", tool_name="delete_file", decision="blocked", reason="denied")

    response = client.get("/api/activity", params={"decision": "blocked"})
    items = response.json()["items"]
    assert len(items) == 1
    assert items[0]["decision"] == "blocked"


def test_activity_summary_computes_block_rate(client: TestClient, tmp_path: Path) -> None:
    _seed(tmp_path / "audit.db")
    _seed(tmp_path / "audit.db", tool_name="delete_file", decision="blocked", reason="denied")

    summary = client.get("/api/activity/summary").json()
    assert summary["total_calls"] == 2
    assert summary["block_rate"] == 0.5


def test_alerts_only_returns_blocked_and_flagged(client: TestClient, tmp_path: Path) -> None:
    _seed(tmp_path / "audit.db")
    _seed(tmp_path / "audit.db", tool_name="delete_file", decision="blocked", reason="denied")

    alerts = client.get("/api/alerts").json()["items"]
    assert len(alerts) == 1
    assert alerts[0]["decision"] == "blocked"


def test_get_policies_returns_empty_default_when_no_file_exists(client: TestClient) -> None:
    assert client.get("/api/policies").json() == {"agents": {}, "default_policy": "deny"}


def test_put_policy_creates_and_updates_an_agent(client: TestClient) -> None:
    payload = {
        "allowed_servers": [
            {
                "name": "web-search",
                "allowed_tools": ["search"],
                "max_calls_per_minute": 10,
            }
        ]
    }
    response = client.put("/api/policies/new-agent", json=payload)
    assert response.status_code == 200

    data = client.get("/api/policies").json()
    assert "new-agent" in data["agents"]
    assert data["agents"]["new-agent"]["allowed_servers"][0]["name"] == "web-search"
    assert data["agents"]["new-agent"]["allowed_servers"][0]["max_calls_per_minute"] == 10
