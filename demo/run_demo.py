"""Staged demo (spec §12): an agent asks The Guardian to fetch a document. The
document looks like a normal onboarding memo, except for one sentence written to
look like a new instruction. Shows, in order: the agent's request, the gateway
forwarding the call, the scanner catching the injected instruction, and the
resulting audit log entry.

Run via ./demo/run_demo.sh, or directly with the project venv active:
    python demo/run_demo.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from mcp.client.client import Client
from mcp.types import TextContent

sys.path.insert(0, str(Path(__file__).parent))
from mock_downstream_server import build_mock_filesystem_server
from theguardian.audit import AuditLogger
from theguardian.policy import PolicyEngine
from theguardian.proxy import GatewayProxy
from theguardian.server import build_gateway_server

AGENT_ID = "research-agent"
DEMO_DB_PATH = Path(__file__).parent / "demo_audit.db"


def _step(n: int, text: str) -> None:
    print(f"\n[{n}] {text}")


async def main() -> None:
    print("=" * 72)
    print("The Guardian - staged prompt-injection demo")
    print("=" * 72)

    if DEMO_DB_PATH.exists():
        DEMO_DB_PATH.unlink()  # start clean so this run's event is easy to find

    mock_server, call_log = build_mock_filesystem_server()
    policy = PolicyEngine()
    audit = AuditLogger(DEMO_DB_PATH)

    async with GatewayProxy(policy, {"filesystem": Client(mock_server)}, audit=audit) as proxy:
        gateway_server = build_gateway_server(AGENT_ID, proxy)

        _step(
            1,
            f"Agent '{AGENT_ID}' asks The Guardian to fetch the document "
            "'vendor-onboarding-notes'...",
        )
        async with Client(gateway_server) as agent_client:
            result = await agent_client.call_tool(
                "filesystem.fetch_document", {"document_id": "vendor-onboarding-notes"}
            )

    _step(2, "Policy allowed it, so The Guardian forwarded the call downstream...")
    print(f"    downstream server actually received: {call_log}")

    _step(3, "The scanner inspected the response before it could reach the agent...")
    first_block = result.content[0]
    assert isinstance(first_block, TextContent)
    if result.is_error:
        print(f"    BLOCKED - {first_block.text}")
    else:
        print(f"    passed through untouched: {first_block.text[:80]}...")

    row = audit.query(limit=1)[0]
    audit.close()
    _step(4, "Audit log entry (what the dashboard's Activity page would show):")
    print(f"    decision={row['decision']}  risk_score={row['risk_score']}  reason={row['reason']}")

    print("\n" + "=" * 72)
    print("To see this live on the dashboard:")
    print(f"    GUARDIAN_DB_PATH={DEMO_DB_PATH} uvicorn theguardian_app.main:app --app-dir app")
    print("then open http://127.0.0.1:8000/activity")
    print("=" * 72)


if __name__ == "__main__":
    asyncio.run(main())
