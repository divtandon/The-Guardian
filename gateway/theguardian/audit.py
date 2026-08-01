"""Audit logger: SQLite-backed record of every proxied tool call and its policy/scan
decision. Schema and indices are explicit rather than delegated to an ORM — every
column and index here backs a query `app/routers/activity.py` actually runs.

Values are redacted before they're written: the audit log exists to help investigate
incidents, and it shouldn't become a second place secrets and file layouts leak from.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Any, Literal

Decision = Literal["allowed", "blocked", "flagged"]

DEFAULT_DB_PATH = Path(
    os.environ.get("GUARDIAN_DB_PATH", str(Path(__file__).parent.parent / "data" / "audit.db"))
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp REAL NOT NULL,
    agent_id TEXT NOT NULL,
    server_name TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    params_redacted TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('allowed', 'blocked', 'flagged')),
    risk_score REAL NOT NULL,
    reason TEXT NOT NULL,
    latency_ms INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_log_timestamp ON audit_log (timestamp);
CREATE INDEX IF NOT EXISTS idx_audit_log_agent_id ON audit_log (agent_id);
CREATE INDEX IF NOT EXISTS idx_audit_log_decision ON audit_log (decision);
"""

_SECRET_LIKE_KEYS = {
    "password",
    "token",
    "api_key",
    "apikey",
    "secret",
    "credential",
    "credentials",
    "authorization",
}
_PATH_LIKE_KEYS = {"path", "file", "filepath", "filename"}
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def _redact_path(path: str) -> str:
    """Keep the filename (useful for triage) but hide the directory structure.

    The hash lets someone correlate repeated calls to the same path without the raw
    path ever being written.
    """
    name = path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1] or path
    digest = hashlib.sha256(path.encode()).hexdigest()[:8]
    return f"<redacted:{digest}>/{name}"


def _redact_value(key: str, value: Any) -> Any:
    lowered = key.lower()
    if lowered in _SECRET_LIKE_KEYS:
        return "***REDACTED***"
    if lowered in _PATH_LIKE_KEYS and isinstance(value, str):
        return _redact_path(value)
    if isinstance(value, str):
        return _EMAIL_RE.sub("***REDACTED-EMAIL***", value)
    return value


def redact_params(params: dict[str, Any]) -> dict[str, Any]:
    return {key: _redact_value(key, value) for key, value in params.items()}


class AuditLogger:
    """Writes and queries the audit_log table."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def log(
        self,
        *,
        agent_id: str,
        server_name: str,
        tool_name: str,
        params: dict[str, Any],
        decision: Decision,
        risk_score: float,
        reason: str,
        latency_ms: int,
    ) -> int:
        cursor = self._conn.execute(
            "INSERT INTO audit_log "
            "(timestamp, agent_id, server_name, tool_name, params_redacted,"
            " decision, risk_score, reason, latency_ms) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                time.time(),
                agent_id,
                server_name,
                tool_name,
                json.dumps(redact_params(params)),
                decision,
                risk_score,
                reason,
                latency_ms,
            ),
        )
        self._conn.commit()
        row_id = cursor.lastrowid
        assert row_id is not None
        return row_id

    def query(
        self,
        *,
        agent_id: str | None = None,
        decision: Decision | None = None,
        min_risk_score: float | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if agent_id is not None:
            clauses.append("agent_id = ?")
            params.append(agent_id)
        if decision is not None:
            clauses.append("decision = ?")
            params.append(decision)
        if min_risk_score is not None:
            clauses.append("risk_score >= ?")
            params.append(min_risk_score)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._conn.execute(
            f"SELECT * FROM audit_log {where} ORDER BY timestamp DESC LIMIT ? OFFSET ?",
            (*params, limit, offset),
        ).fetchall()
        return [dict(row) for row in rows]
