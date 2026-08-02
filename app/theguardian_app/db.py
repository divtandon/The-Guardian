"""Read-side SQLite access to the audit log `gateway/theguardian/audit.py` writes.

Deliberately independent of the `gateway` package (no import of `theguardian.audit`)
so the two services stay decoupled the way `docker-compose.yml` deploys them — the
app only needs to know the file path and the shape of one table, not the gateway's
code. Queries here favor real SQL aggregation (GROUP BY / COUNT / AVG) over pulling
every row into Python and summing in a loop.
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(
    os.environ.get(
        "GUARDIAN_DB_PATH", str(Path(__file__).parent.parent.parent / "gateway" / "data" / "audit.db")
    )
)


def get_connection(db_path: str | Path | None = None) -> sqlite3.Connection:
    # read the module global at call time (not as a bound default) so tests can
    # monkeypatch DEFAULT_DB_PATH and have it actually take effect
    resolved_path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    # sqlite3 will not create a missing parent directory itself — if the
    # dashboard is started before the gateway has ever logged anything,
    # gateway/data/ may not exist yet, and connect() would just fail
    resolved_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(resolved_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _table_exists(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'audit_log'"
    ).fetchone()
    return row is not None


def fetch_activity(
    conn: sqlite3.Connection,
    *,
    agent_id: str | None = None,
    decision: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """The gateway hasn't necessarily logged anything yet the first time the
    dashboard starts, so a missing table is "no activity," not an error."""
    if not _table_exists(conn):
        return []

    clauses: list[str] = []
    params: list[Any] = []
    if agent_id is not None:
        clauses.append("agent_id = ?")
        params.append(agent_id)
    if decision is not None:
        clauses.append("decision = ?")
        params.append(decision)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    rows = conn.execute(
        f"SELECT * FROM audit_log {where} ORDER BY timestamp DESC LIMIT ? OFFSET ?",
        (*params, limit, offset),
    ).fetchall()
    return [dict(row) for row in rows]


def fetch_alerts(
    conn: sqlite3.Connection, *, min_risk_score: float = 0.0, limit: int = 100
) -> list[dict[str, Any]]:
    """Every blocked/flagged event, optionally narrowed to a minimum risk score.

    Policy-blocked calls carry risk_score 0.0 (the scanner never ran), so this is an
    AND narrowing filter, not an OR — an OR here would make every allowed call an
    "alert" the moment min_risk_score is 0.0, which defeats the point of the page.
    """
    if not _table_exists(conn):
        return []
    rows = conn.execute(
        "SELECT * FROM audit_log WHERE decision IN ('flagged', 'blocked') AND risk_score >= ?"
        " ORDER BY timestamp DESC LIMIT ?",
        (min_risk_score, limit),
    ).fetchall()
    return [dict(row) for row in rows]


def fetch_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    """Aggregate stats for the activity feed's summary panel — block rate and the
    most-denied tools, computed with SQL aggregation rather than a Python loop."""
    if not _table_exists(conn):
        return {"total_calls": 0, "block_rate": 0.0, "flag_rate": 0.0, "top_denied_tools": []}

    total_calls = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    if total_calls == 0:
        return {"total_calls": 0, "block_rate": 0.0, "flag_rate": 0.0, "top_denied_tools": []}

    blocked = conn.execute(
        "SELECT COUNT(*) FROM audit_log WHERE decision = 'blocked'"
    ).fetchone()[0]
    flagged = conn.execute(
        "SELECT COUNT(*) FROM audit_log WHERE decision = 'flagged'"
    ).fetchone()[0]
    top_denied = conn.execute(
        "SELECT server_name, tool_name, COUNT(*) AS denied_count"
        " FROM audit_log WHERE decision = 'blocked'"
        " GROUP BY server_name, tool_name"
        " ORDER BY denied_count DESC LIMIT 5"
    ).fetchall()

    return {
        "total_calls": total_calls,
        "block_rate": round(blocked / total_calls, 4),
        "flag_rate": round(flagged / total_calls, 4),
        "top_denied_tools": [dict(row) for row in top_denied],
    }
