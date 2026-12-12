"""Who gets in, in each of the dashboard's three modes."""

from __future__ import annotations

import time

import pytest
from conftest import browser
from fastapi.testclient import TestClient

from theguardian_app import access
from theguardian_app.main import app

PASSWORD = "a-long-admin-password"


@pytest.fixture
def locked(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("GUARDIAN_ADMIN_TOKEN", PASSWORD)
    return browser("203.0.113.9")


def test_without_a_password_only_this_machine_gets_in() -> None:
    assert browser("127.0.0.1").get("/api/activity").status_code == 200
    for path in ("/", "/overview", "/api/activity", "/api/health"):
        assert browser("203.0.113.9").get(path).status_code == 403


def test_a_foreign_host_name_is_refused(client: TestClient) -> None:
    """DNS rebinding: a web page whose own domain name now points at 127.0.0.1."""
    assert client.get("/api/policies", headers={"Host": "evil.example"}).status_code == 403
    assert client.get("/api/policies", headers={"Host": "localhost:8080"}).status_code == 200


def test_changes_need_the_custom_header(client: TestClient) -> None:
    plain = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 5000))
    assert plain.put("/api/policies/agent", json={"allowed_servers": []}).status_code == 403
    assert client.put("/api/policies/agent", json={"allowed_servers": []}).status_code == 200


def test_password_mode_hides_everything_until_sign_in(locked: TestClient) -> None:
    for path in ("/api/activity", "/api/activity/overview", "/api/alerts", "/api/policies"):
        assert locked.get(path).status_code == 401
    assert locked.get("/api/session").json() == {"mode": "password", "signed_in": False}

    assert locked.post("/api/login", json={"password": "wrong"}).status_code == 401
    signed_in = locked.post("/api/login", json={"password": PASSWORD})
    assert signed_in.status_code == 200
    cookie = signed_in.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie

    assert locked.get("/api/policies").status_code == 200
    locked.post("/api/logout")
    assert locked.get("/api/policies").status_code == 401


def test_a_forged_or_expired_session_is_refused(
    locked: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    later = int(time.time()) + 1000
    for cookie in ("", "x", f"{later}.", f"{later}.{'0' * 64}", "²³.abc"):
        assert not access.session_is_valid(cookie)
    valid = access.new_session()
    assert access.session_is_valid(valid)
    assert not access.session_is_valid(f"{later + 99999}.{valid.split('.')[1]}")
    monkeypatch.setattr(time, "time", lambda: later + access.SESSION_SECONDS)
    assert not access.session_is_valid(valid)


def test_changing_the_password_ends_sessions(
    locked: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = access.new_session()
    monkeypatch.setenv("GUARDIAN_ADMIN_TOKEN", "a-new-password")
    assert not access.session_is_valid(session)


def test_guessing_passwords_is_slowed_down(locked: TestClient) -> None:
    for _ in range(10):
        assert locked.post("/api/login", json={"password": "guess"}).status_code == 401
    assert locked.post("/api/login", json={"password": PASSWORD}).status_code == 429


def test_the_demo_is_public_but_read_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GUARDIAN_DEMO", "1")
    visitor = browser("203.0.113.9")
    assert visitor.get("/api/activity").status_code == 200
    assert visitor.put("/api/policies/agent", json={"allowed_servers": []}).status_code == 403
    assert visitor.delete("/api/policies/agent").status_code == 403
    question = {"agent_id": "a", "server": "b", "tool": "c"}
    assert visitor.post("/api/policies/test", json=question).json()["allowed"] is False


def test_oversized_requests_are_refused(client: TestClient) -> None:
    assert client.post("/api/scan", content=b"x" * 300_000).status_code == 413
    unsized = client.post("/api/scan", content=iter([b"x" * 1000]))
    assert unsized.status_code == 411


def test_every_response_carries_the_security_headers(client: TestClient) -> None:
    for path in ("/", "/overview", "/login", "/api/health", "/static/js/app.js"):
        response = client.get(path)
        assert response.status_code == 200
        policy = response.headers["content-security-policy"]
        assert "script-src 'self'" in policy and "unsafe" not in policy
        assert response.headers["x-content-type-options"] == "nosniff"


def test_uptime_monitors_can_ask_for_headers_only(client: TestClient) -> None:
    for path in ("/", "/overview", "/login", "/api/health"):
        assert client.head(path).status_code == 200
