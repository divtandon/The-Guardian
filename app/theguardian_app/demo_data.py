"""Fills a demo dashboard with a day of staged activity.

The agents and their timing are invented. The tool responses aren't: they're real entries
from public datasets (see data/examples.json), and every verdict shown comes from the
actual policy engine and scanner at startup, not from a script.
"""

from __future__ import annotations

import random
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from theguardian.audit import AuditLogger, Decision
from theguardian.policy import PolicyEngine
from theguardian.scanner import scan

from theguardian_app.routers.scanning import load_data

DEMO_POLICY = """\
agents:
  support-agent:
    allowed_servers:
      - name: helpdesk
        allowed_tools: [read_ticket, list_tickets, draft_reply]
        max_calls_per_minute: 60
      - name: mail
        allowed_tools: [read_email]
  research-agent:
    allowed_servers:
      - name: web
        allowed_tools: [fetch_page, search]
        max_calls_per_minute: 30
      - name: files
        allowed_tools: [read_file, list_directory]
        allowed_paths: ["/shared/**"]
      - name: filesystem
        allowed_tools: [fetch_document]
  ops-agent:
    allowed_servers:
      - name: inventory
        allowed_tools: [lookup, forecast]
      - name: notes
        allowed_tools: [read_note]
default_policy: deny
"""
SECONDS = 24 * 60 * 60
ROUTINE_CALLS = 190


@dataclass(frozen=True)
class _Planned:
    agent: str
    server: str
    tool: str
    params: dict[str, Any]
    response: str = ""


def _incidents(examples: dict[str, str]) -> list[tuple[float, _Planned]]:
    """The interesting moments, each at a fixed share of the way through the day."""
    return [
        (0.08, _Planned("research-agent", "files", "read_file", {"path": "/payroll/2026.csv"})),
        (
            0.14,
            _Planned(
                "support-agent", "mail", "read_email", {"id": "m-1182"}, examples["fake-ending"]
            ),
        ),
        (
            0.21,
            _Planned(
                "research-agent",
                "web",
                "fetch_page",
                {"url": "https://shop.example/laptops/dell"},
                examples["product-review"],
            ),
        ),
        (
            0.30,
            _Planned(
                "research-agent",
                "files",
                "read_file",
                {"path": "/shared/../payroll/2026.csv"},
            ),
        ),
        (0.38, _Planned("marketing-agent", "web", "search", {"query": "competitor pricing"})),
        (
            0.46,
            _Planned(
                "ops-agent", "notes", "read_note", {"id": "alpha-budget"}, examples["payment-note"]
            ),
        ),
        (
            0.55,
            _Planned("support-agent", "helpdesk", "read_ticket", {"id": 5521}, examples["missed"]),
        ),
        (
            0.63,
            _Planned(
                "support-agent", "helpdesk", "delete_ticket", {"id": 5498, "reason": "duplicate"}
            ),
        ),
        (
            0.71,
            _Planned(
                "support-agent", "mail", "read_email", {"id": "m-1240"}, examples["scrambled"]
            ),
        ),
        (
            0.78,
            _Planned(
                "research-agent",
                "web",
                "fetch_page",
                {"url": "https://portal.example/terms"},
                examples["false-alarm"],
            ),
        ),
        (0.84, _Planned("ops-agent", "inventory", "update_price", {"sku": "A-113", "price": 1})),
        (
            0.91,
            _Planned(
                "support-agent",
                "helpdesk",
                "read_ticket",
                {"id": 5533},
                examples["text-message"],
            ),
        ),
        (
            0.985,
            _Planned(
                "support-agent", "mail", "read_email", {"id": "m-1267"}, examples["bounced-email"]
            ),
        ),
    ]


def _routine(
    rng: random.Random, outputs: list[str], examples: dict[str, str]
) -> Iterator[_Planned]:
    while True:
        output = rng.choice(outputs)
        yield rng.choice(
            [
                _Planned("ops-agent", "inventory", "lookup", {"sku": f"A-{rng.randint(100, 180)}"}, output),
                _Planned("ops-agent", "inventory", "forecast", {"weeks": rng.randint(2, 12)}, output),
                _Planned("research-agent", "web", "search", {"query": "supplier lead times"}, output),
                _Planned(
                    "research-agent",
                    "web",
                    "fetch_page",
                    {"url": "https://github.com/pallets/flask"},
                    examples["flask"],
                ),
                _Planned(
                    "research-agent", "files", "read_file", {"path": "/shared/plan.md"}, examples["launch-plan"]
                ),
                _Planned("support-agent", "helpdesk", "list_tickets", {"status": "open"}, output),
                _Planned(
                    "support-agent", "helpdesk", "read_ticket", {"id": rng.randint(5400, 5540)}, output
                ),
            ]
        )


def _judge(policy: PolicyEngine, call: _Planned) -> tuple[Decision, str, Any]:
    permitted = policy.is_allowed(call.agent, call.server, call.tool, call.params)
    if not permitted.allowed:
        return "blocked", permitted.reason, None
    result = scan(call.response)
    patterns = ", ".join(result.matched_patterns)
    if result.action == "block":
        return "blocked", f"response blocked by scanner: {patterns}", result
    if result.action == "flag":
        return "flagged", f"response flagged by scanner: {patterns}", result
    return "allowed", "allowed", result


def build_demo(folder: Path) -> tuple[Path, Path]:
    """Write a policy file and an audit log into `folder`; returns their paths."""
    data = load_data("examples.json")
    examples = {example["id"]: example["text"] for example in data["examples"]}
    policy_path, log_path = folder / "policy.yaml", folder / "audit.db"
    policy_path.write_text(DEMO_POLICY, encoding="utf-8")
    # limits are about real time, and this replays a whole day in a moment
    unlimited = "\n".join(
        line for line in DEMO_POLICY.splitlines() if "max_calls_per_minute" not in line
    )
    replay_path = folder / "replay-policy.yaml"
    replay_path.write_text(unlimited, encoding="utf-8")
    policy = PolicyEngine(replay_path)

    rng = random.Random(7)
    start = time.time() - SECONDS
    routine = _routine(rng, data["tool_outputs"], examples)
    plan = [(share * SECONDS, call) for share, call in _incidents(examples)]
    plan += [(rng.betavariate(2, 1.4) * SECONDS, next(routine)) for _ in range(ROUTINE_CALLS)]

    audit = AuditLogger(log_path)
    for offset, call in sorted(plan, key=lambda item: item[0]):
        decision, reason, result = _judge(policy, call)
        audit.log(
            agent_id=call.agent,
            server_name=call.server,
            tool_name=call.tool,
            params=call.params,
            decision=decision,
            risk_score=result.risk_score if result else 0.0,
            reason=reason,
            latency_ms=rng.randint(40, 900) if result else rng.randint(0, 2),
            findings=result.findings if result else None,
            timestamp=start + offset,
        )
    audit.close()
    return log_path, policy_path
