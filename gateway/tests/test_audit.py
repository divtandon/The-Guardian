from __future__ import annotations

from pathlib import Path

import pytest

from theguardian.audit import AuditLogger, redact_params


@pytest.fixture
def logger(tmp_path: Path) -> AuditLogger:
    log = AuditLogger(tmp_path / "audit.db")
    yield log  # type: ignore[misc]
    log.close()


def test_log_and_query_roundtrip(logger: AuditLogger) -> None:
    logger.log(
        agent_id="research-agent",
        server_name="filesystem",
        tool_name="read_file",
        params={"path": "/data/public/report.txt"},
        decision="allowed",
        risk_score=0.0,
        reason="allowed",
        latency_ms=12,
    )

    rows = logger.query()
    assert len(rows) == 1
    row = rows[0]
    assert row["agent_id"] == "research-agent"
    assert row["server_name"] == "filesystem"
    assert row["tool_name"] == "read_file"
    assert row["decision"] == "allowed"
    assert row["risk_score"] == 0.0
    assert row["latency_ms"] == 12
    assert "id" in row and "timestamp" in row


def test_secret_like_params_are_fully_redacted() -> None:
    redacted = redact_params({"api_key": "sk-abc123", "password": "hunter2", "note": "fine"})
    assert redacted["api_key"] == "***REDACTED***"
    assert redacted["password"] == "***REDACTED***"
    assert redacted["note"] == "fine"


def test_path_params_keep_filename_but_hide_directory() -> None:
    redacted = redact_params({"path": "/data/private/customer_list.csv"})
    assert redacted["path"].endswith("/customer_list.csv")
    assert "private" not in redacted["path"]


def test_path_redaction_is_deterministic_for_the_same_path() -> None:
    a = redact_params({"path": "/data/public/report.txt"})["path"]
    b = redact_params({"path": "/data/public/report.txt"})["path"]
    c = redact_params({"path": "/data/public/other.txt"})["path"]
    assert a == b
    assert a != c


def test_email_shaped_values_are_redacted_regardless_of_key_name() -> None:
    redacted = redact_params({"query": "forward results to alice@example.com please"})
    assert "alice@example.com" not in redacted["query"]
    assert "***REDACTED-EMAIL***" in redacted["query"]


def test_query_filters_by_agent_id_and_decision(logger: AuditLogger) -> None:
    logger.log(
        agent_id="research-agent",
        server_name="filesystem",
        tool_name="read_file",
        params={},
        decision="allowed",
        risk_score=0.0,
        reason="allowed",
        latency_ms=1,
    )
    logger.log(
        agent_id="research-agent",
        server_name="filesystem",
        tool_name="delete_file",
        params={},
        decision="blocked",
        risk_score=0.0,
        reason="tool explicitly denied",
        latency_ms=1,
    )
    logger.log(
        agent_id="other-agent",
        server_name="filesystem",
        tool_name="read_file",
        params={},
        decision="allowed",
        risk_score=0.0,
        reason="allowed",
        latency_ms=1,
    )

    assert len(logger.query(agent_id="research-agent")) == 2
    assert len(logger.query(decision="blocked")) == 1
    assert len(logger.query(agent_id="research-agent", decision="blocked")) == 1


def test_query_filters_by_min_risk_score_and_respects_limit(logger: AuditLogger) -> None:
    for score in (0.1, 0.5, 0.9):
        logger.log(
            agent_id="research-agent",
            server_name="web-search",
            tool_name="fetch",
            params={},
            decision="flagged",
            risk_score=score,
            reason="scanned",
            latency_ms=1,
        )

    assert len(logger.query(min_risk_score=0.5)) == 2
    assert len(logger.query(limit=1)) == 1


def test_query_orders_most_recent_first(logger: AuditLogger) -> None:
    logger.log(
        agent_id="research-agent",
        server_name="filesystem",
        tool_name="read_file",
        params={},
        decision="allowed",
        risk_score=0.0,
        reason="first",
        latency_ms=1,
    )
    logger.log(
        agent_id="research-agent",
        server_name="filesystem",
        tool_name="read_file",
        params={},
        decision="allowed",
        risk_score=0.0,
        reason="second",
        latency_ms=1,
    )

    rows = logger.query()
    assert rows[0]["reason"] == "second"
    assert rows[1]["reason"] == "first"
