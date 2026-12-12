"""The audit log has to notice being edited, and must not store secrets itself."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any

import pytest

from theguardian.audit import AuditLogger
from theguardian.models import Finding

ENTRY: dict[str, Any] = {
    "agent_id": "a",
    "server_name": "fs",
    "tool_name": "read",
    "params": {"q": "x"},
    "decision": "allowed",
    "risk_score": 0,
    "reason": "allowed",
    "latency_ms": 1,
}


@pytest.fixture
def log(tmp_path: Path) -> AuditLogger:
    logger = AuditLogger(tmp_path / "audit.db")
    for n in range(5):
        logger.log(**{**ENTRY, "reason": f"entry {n}"})
    return logger


def test_untouched_log_verifies(log: AuditLogger) -> None:
    check = log.verify()
    assert check.ok
    assert check.entries == 5


@pytest.mark.parametrize(
    "tampering",
    [
        "UPDATE audit_log SET decision = 'blocked' WHERE id = 3",
        "UPDATE audit_log SET entry_hash = '' WHERE id = 3",
        "DELETE FROM audit_log WHERE id = 2",
    ],
)
def test_editing_history_is_detected(log: AuditLogger, tmp_path: Path, tampering: str) -> None:
    with sqlite3.connect(tmp_path / "audit.db") as conn:
        conn.execute(tampering)
    check = log.verify()
    assert not check.ok
    assert check.broken_at == 3


def test_a_keyed_chain_cannot_be_checked_without_the_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GUARDIAN_AUDIT_KEY", "k1")
    AuditLogger(tmp_path / "k.db").log(**ENTRY)
    assert AuditLogger(tmp_path / "k.db").verify().ok
    monkeypatch.setenv("GUARDIAN_AUDIT_KEY", "k2")
    assert not AuditLogger(tmp_path / "k.db").verify().ok


def test_parallel_writers_keep_one_unbroken_chain(tmp_path: Path) -> None:
    loggers = [AuditLogger(tmp_path / "p.db") for _ in range(4)]

    def write(logger: AuditLogger) -> None:
        for _ in range(15):
            logger.log(**ENTRY)

    threads = [threading.Thread(target=write, args=(logger,)) for logger in loggers]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    check = loggers[0].verify()
    assert check.ok
    assert check.entries == 60


def test_old_database_is_upgraded_in_place(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:
        conn.execute(
            "CREATE TABLE audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp REAL,"
            " agent_id TEXT, server_name TEXT, tool_name TEXT, params_redacted TEXT,"
            " decision TEXT, risk_score REAL, reason TEXT, latency_ms INTEGER)"
        )
        conn.execute(
            "INSERT INTO audit_log VALUES (1, 1.0, 'a', 'fs', 'read', '{}', 'allowed', 0, 'x', 1)"
        )
    logger = AuditLogger(path)
    logger.log(**ENTRY)
    assert logger.verify().ok
    assert len(logger.query()) == 2


def test_secrets_are_masked_wherever_they_appear(tmp_path: Path) -> None:
    logger = AuditLogger(tmp_path / "s.db")
    key = "AKIA" + "ABCDEFGHIJKLMNOP"
    logger.log(
        **{
            **ENTRY,
            "params": {"body": {"text": f"use {key}", "token": "abc"}, "to": ["x@y.com"]},
            "reason": f"saw {key}",
        },
        findings=[Finding(category="exfiltration", evidence=f"send {key} to bob@evil.com")],
    )
    stored = str(logger.query()[0])
    assert key not in stored
    assert "bob@evil.com" not in stored
    assert "x@y.com" not in stored
    assert "'abc'" not in stored
