"""Audit logger: SQLite-backed record of every proxied tool call and its policy/scan
decision. Schema and indices are explicit rather than delegated to an ORM — every
column and index here backs a query `app/routers/activity.py` actually runs.

Values are redacted before they're written: the audit log exists to help investigate
incidents, and it shouldn't become a second place secrets and file layouts leak from.

Each entry stores a hash covering its own contents and the entry before it, so editing,
deleting or reordering past entries breaks the chain and `verify()` says where. With
GUARDIAN_AUDIT_KEY set the hash is keyed, so someone who can write to the database but
doesn't hold the key can't rebuild a convincing chain either.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from theguardian.models import Finding
from theguardian.secrets import mask_secrets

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
    latency_ms INTEGER NOT NULL,
    findings TEXT NOT NULL DEFAULT '[]',
    entry_hash TEXT NOT NULL DEFAULT ''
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


def _redact_text(text: str) -> str:
    return _EMAIL_RE.sub("***REDACTED-EMAIL***", mask_secrets(text))


def _redact_value(key: str, value: Any) -> Any:
    lowered = key.lower()
    if lowered in _SECRET_LIKE_KEYS:
        return "***REDACTED***"
    if isinstance(value, dict):
        return redact_params(value)
    if isinstance(value, list):
        return [_redact_value(key, item) for item in value]
    if not isinstance(value, str):
        return value
    return _redact_path(value) if lowered in _PATH_LIKE_KEYS else _redact_text(value)


def redact_params(params: dict[str, Any]) -> dict[str, Any]:
    return {key: _redact_value(key, value) for key, value in params.items()}


_HASHED_COLUMNS = (
    "timestamp",
    "agent_id",
    "server_name",
    "tool_name",
    "params_redacted",
    "decision",
    "risk_score",
    "reason",
    "latency_ms",
    "findings",
)


def _entry_hash(previous: str, values: tuple[Any, ...], key: bytes) -> str:
    message = json.dumps([previous, *values], ensure_ascii=True).encode()
    if key:
        return hmac.new(key, message, hashlib.sha256).hexdigest()
    return hashlib.sha256(message).hexdigest()


@dataclass(frozen=True)
class ChainCheck:
    """Whether the log is intact, and the first entry that isn't if it was changed."""

    ok: bool
    entries: int
    broken_at: int | None = None
    last_hash: str = ""


class AuditLogger:
    """Writes and queries the audit_log table."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._key = os.environ.get("GUARDIAN_AUDIT_KEY", "").encode()
        self._lock = threading.Lock()
        # autocommit mode: log() opens its own transaction explicitly
        self._conn = sqlite3.connect(
            self._path, check_same_thread=False, isolation_level=None, timeout=10
        )
        self._conn.row_factory = sqlite3.Row
        # lets the dashboard read while the gateway writes
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(_SCHEMA)
        self._upgrade()

    def _upgrade(self) -> None:
        """Add the columns that logs created by version 0.1 don't have."""
        existing = {row["name"] for row in self._conn.execute("PRAGMA table_info(audit_log)")}
        for column, default in (("findings", "'[]'"), ("entry_hash", "''")):
            if column not in existing:
                self._conn.execute(
                    f"ALTER TABLE audit_log ADD COLUMN {column} TEXT NOT NULL DEFAULT {default}"
                )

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
        findings: list[Finding] | None = None,
        timestamp: float | None = None,
    ) -> int:
        evidence = [
            {**finding.model_dump(), "evidence": _redact_text(finding.evidence)}
            for finding in findings or []
        ]
        values = (
            time.time() if timestamp is None else timestamp,
            agent_id,
            server_name,
            tool_name,
            json.dumps(redact_params(params), default=str),
            decision,
            float(risk_score),
            _redact_text(reason),
            latency_ms,
            json.dumps(evidence),
        )
        with self._lock:
            # take the write lock before reading the last hash, so two processes
            # logging at the same moment can't both chain onto the same entry
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                last = self._conn.execute(
                    "SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1"
                ).fetchone()
                entry_hash = _entry_hash(last["entry_hash"] if last else "", values, self._key)
                cursor = self._conn.execute(
                    f"INSERT INTO audit_log ({', '.join(_HASHED_COLUMNS)}, entry_hash)"
                    f" VALUES ({', '.join('?' * (len(_HASHED_COLUMNS) + 1))})",
                    (*values, entry_hash),
                )
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
        row_id = cursor.lastrowid
        assert row_id is not None
        return row_id

    def verify(self) -> ChainCheck:
        """Recompute every hash. Entries from before hashing existed are skipped, but only
        at the start of the log: an unhashed entry after a hashed one is tampering."""
        previous, entries, started = "", 0, False
        for row in self._conn.execute("SELECT * FROM audit_log ORDER BY id"):
            entries += 1
            if not started and not row["entry_hash"]:
                continue
            started = True
            expected = _entry_hash(
                previous, tuple(row[column] for column in _HASHED_COLUMNS), self._key
            )
            if not hmac.compare_digest(expected, row["entry_hash"]):
                return ChainCheck(False, entries, broken_at=row["id"], last_hash=previous)
            previous = row["entry_hash"]
        return ChainCheck(True, entries, last_hash=previous)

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
