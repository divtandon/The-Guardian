"""Read-side SQLite access to the audit log that the gateway writes.

Nothing here writes to the log. Queries use SQL aggregation (GROUP BY, COUNT) rather
than pulling every row into Python and adding them up.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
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


def _readable(row: sqlite3.Row) -> dict[str, Any]:
    """A row with its JSON columns decoded. Logs from version 0.1 have no findings."""
    entry = dict(row)
    entry["params"] = json.loads(entry["params_redacted"])
    entry["findings"] = json.loads(entry.get("findings") or "[]")
    return entry


def fetch_activity(
    conn: sqlite3.Connection,
    *,
    agent_id: str | None = None,
    decision: str | None = None,
    search: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """The gateway hasn't necessarily logged anything yet the first time the
    dashboard starts, so a missing table is "no activity," not an error."""
    if not _table_exists(conn):
        return []

    clauses: list[str] = []
    params: list[Any] = []
    if agent_id:
        clauses.append("agent_id = ?")
        params.append(agent_id)
    if decision == "stopped":
        clauses.append("decision IN ('blocked', 'flagged')")
    elif decision:
        clauses.append("decision = ?")
        params.append(decision)
    if search:
        pattern = "%" + re.sub(r"([\\%_])", r"\\\1", search) + "%"
        columns = ("agent_id", "server_name", "tool_name", "reason", "params_redacted")
        matches = " OR ".join(column + r" LIKE ? ESCAPE '\'" for column in columns)
        clauses.append(f"({matches})")
        params += [pattern] * len(columns)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    rows = conn.execute(
        f"SELECT * FROM audit_log {where} ORDER BY timestamp DESC, id DESC LIMIT ? OFFSET ?",
        (*params, limit, offset),
    ).fetchall()
    return [_readable(row) for row in rows]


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
    return [_readable(row) for row in rows]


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


def fetch_overview(
    conn: sqlite3.Connection, *, hours: int = 24, buckets: int = 24, now: float | None = None
) -> dict[str, Any]:
    """Everything the overview page shows for a recent window, aggregated by SQLite."""
    end = time.time() if now is None else now
    start = end - hours * 3600
    width = hours * 3600 / buckets
    timeline = [
        {"start": start + width * index, "allowed": 0, "flagged": 0, "blocked": 0}
        for index in range(buckets)
    ]
    empty: dict[str, Any] = {
        "hours": hours,
        "totals": {"allowed": 0, "flagged": 0, "blocked": 0},
        "timeline": timeline,
        "agents": [],
        "refused_tools": [],
    }
    if not _table_exists(conn):
        return empty

    window = (start, end)
    for row in conn.execute(
        "SELECT CAST((timestamp - ?) / ? AS INTEGER) AS bucket, decision, COUNT(*) AS calls"
        " FROM audit_log WHERE timestamp >= ? AND timestamp <= ? GROUP BY bucket, decision",
        (start, width, *window),
    ):
        timeline[min(row["bucket"], buckets - 1)][row["decision"]] += row["calls"]
        empty["totals"][row["decision"]] += row["calls"]

    empty["agents"] = [
        dict(row)
        for row in conn.execute(
            "SELECT agent_id, COUNT(*) AS calls, SUM(decision = 'blocked') AS blocked,"
            " SUM(decision = 'flagged') AS flagged, MAX(timestamp) AS last_seen"
            " FROM audit_log WHERE timestamp >= ? AND timestamp <= ?"
            " GROUP BY agent_id ORDER BY blocked DESC, calls DESC LIMIT 8",
            window,
        )
    ]
    empty["refused_tools"] = [
        dict(row)
        for row in conn.execute(
            "SELECT server_name, tool_name, COUNT(*) AS blocked FROM audit_log"
            " WHERE decision = 'blocked' AND timestamp >= ? AND timestamp <= ?"
            " GROUP BY server_name, tool_name ORDER BY blocked DESC, tool_name LIMIT 6",
            window,
        )
    ]
    return empty


def fetch_agents(conn: sqlite3.Connection) -> list[str]:
    if not _table_exists(conn):
        return []
    rows = conn.execute("SELECT DISTINCT agent_id FROM audit_log ORDER BY agent_id")
    return [row["agent_id"] for row in rows]
