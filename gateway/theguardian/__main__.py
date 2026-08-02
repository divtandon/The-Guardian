"""Runs the gateway as a standalone, network-reachable service (streamable HTTP)
so `docker-compose up` produces a real running container, not just a library.

For this PoC the only downstream wired up is the mock filesystem server in
`demo/` — a real downstream integration is explicitly out of scope for v1
(see PROJECT_SPEC.md §4). `demo/run_demo.sh` is the actual scripted walkthrough;
this entrypoint exists so the container has something legitimate to run.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

import uvicorn
from mcp.client.client import Client

_DEFAULT_DEMO_PATH = Path(__file__).parent.parent.parent / "demo"
DEMO_PATH = Path(os.environ.get("GUARDIAN_DEMO_PATH", str(_DEFAULT_DEMO_PATH)))
# a real (non-editable) `pip install .` copies this file into site-packages, so the
# __file__-relative default only resolves correctly for an editable/dev install —
# the env var is what makes this work from a built Docker image (see gateway/Dockerfile)
sys.path.insert(0, str(DEMO_PATH))
from mock_downstream_server import build_mock_filesystem_server  # type: ignore[import-not-found]

from theguardian.audit import AuditLogger
from theguardian.policy import PolicyEngine
from theguardian.proxy import GatewayProxy
from theguardian.server import build_gateway_server

AGENT_ID = os.environ.get("GUARDIAN_AGENT_ID", "research-agent")
HOST = os.environ.get("GUARDIAN_HOST", "0.0.0.0")
PORT = int(os.environ.get("GUARDIAN_PORT", "8765"))


async def main() -> None:
    mock_server, _ = build_mock_filesystem_server()
    policy = PolicyEngine()
    audit = AuditLogger()

    async with GatewayProxy(policy, {"filesystem": Client(mock_server)}, audit=audit) as proxy:
        gateway_server = build_gateway_server(AGENT_ID, proxy)
        asgi_app = gateway_server.streamable_http_app(host=HOST)
        config = uvicorn.Config(asgi_app, host=HOST, port=PORT, log_level="info")
        await uvicorn.Server(config).serve()


if __name__ == "__main__":
    asyncio.run(main())
