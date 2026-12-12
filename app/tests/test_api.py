from __future__ import annotations

import sqlite3
import time
from contextlib import closing
from pathlib import Path

from fastapi.testclient import TestClient
from theguardian.audit import AuditLogger


def _seed(db_path: Path, **overrides: object) -> None:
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


def test_stopped_means_blocked_or_flagged(client: TestClient, tmp_path: Path) -> None:
    for decision in ("allowed", "blocked", "flagged"):
        _seed(tmp_path / "audit.db", decision=decision)
    items = client.get("/api/activity", params={"decision": "stopped"}).json()["items"]
    assert {item["decision"] for item in items} == {"blocked", "flagged"}


def test_search_treats_wildcards_as_plain_text(client: TestClient, tmp_path: Path) -> None:
    _seed(tmp_path / "audit.db", tool_name="read_file")
    _seed(tmp_path / "audit.db", tool_name="readXfile")

    def found(text: str) -> list[str]:
        items = client.get("/api/activity", params={"search": text}).json()["items"]
        return [item["tool_name"] for item in items]

    assert found("read_file") == ["read_file"]  # "_" would match any letter in raw SQL
    assert found("%") == []
    assert found("' OR 1=1 --") == []


def test_overview_counts_only_the_chosen_window(client: TestClient, tmp_path: Path) -> None:
    now = time.time()
    _seed(tmp_path / "audit.db", timestamp=now - 60, decision="blocked")
    _seed(tmp_path / "audit.db", timestamp=now - 30 * 3600)

    day = client.get("/api/activity/overview").json()
    assert day["totals"] == {"allowed": 0, "flagged": 0, "blocked": 1}
    assert len(day["timeline"]) == 24
    assert day["timeline"][-1]["blocked"] == 1
    two_days = client.get("/api/activity/overview", params={"hours": 48}).json()
    assert two_days["totals"]["allowed"] == 1


def test_verify_notices_an_edited_log(client: TestClient, tmp_path: Path) -> None:
    for _ in range(3):
        _seed(tmp_path / "audit.db")
    assert client.get("/api/activity/verify").json() == {
        "ok": True,
        "entries": 3,
        "broken_at": None,
    }
    with closing(sqlite3.connect(tmp_path / "audit.db")) as conn, conn:
        conn.execute("UPDATE audit_log SET agent_id = 'someone-else' WHERE id = 2")
    check = client.get("/api/activity/verify").json()
    assert (check["ok"], check["broken_at"]) == (False, 2)


def test_policy_changes_are_checked(client: TestClient) -> None:
    bad = {"allowed_servers": [{"name": "files", "alowed_tools": ["read_file"]}]}
    assert client.put("/api/policies/agent", json=bad).status_code == 422
    assert client.put("/api/policies/bad%20name!", json={"allowed_servers": []}).status_code == 422
    assert client.get("/api/policies").json()["agents"] == {}


def test_a_broken_policy_file_is_never_overwritten(client: TestClient, tmp_path: Path) -> None:
    policy = tmp_path / "policy.yaml"
    policy.write_text("agents: [this is not right", encoding="utf-8")
    assert client.put("/api/policies/agent", json={"allowed_servers": []}).status_code == 409
    assert policy.read_text(encoding="utf-8") == "agents: [this is not right"


def test_delete_policy(client: TestClient) -> None:
    client.put("/api/policies/agent", json={"allowed_servers": []})
    assert client.delete("/api/policies/agent").status_code == 200
    assert client.delete("/api/policies/agent").status_code == 404


def test_asking_what_the_policy_would_do(client: TestClient) -> None:
    grant = {"name": "files", "allowed_tools": ["read"], "allowed_paths": ["/shared/**"]}
    client.put("/api/policies/agent", json={"allowed_servers": [grant]})

    def allowed(path: str) -> bool:
        call = {"agent_id": "agent", "server": "files", "tool": "read", "params": {"path": path}}
        return bool(client.post("/api/policies/test", json=call).json()["allowed"])

    assert allowed("/shared/plan.md")
    assert not allowed("/shared/../private/salaries.csv")
