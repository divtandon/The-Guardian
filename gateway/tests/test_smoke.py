"""End-to-end smoke test: gateway server + proxy + policy engine wired up against the
mock downstream server, exercising a real MCP client/server round trip over an
in-process transport (no subprocess needed).

This is what spec section 11's Phase 1 checklist calls out explicitly: confirm a
disallowed call is blocked before it ever reaches the real downstream server.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from mcp.client.client import Client

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "demo"))
from mock_downstream_server import build_mock_filesystem_server

from theguardian.policy import PolicyEngine
from theguardian.proxy import GatewayProxy
from theguardian.server import build_gateway_server


@pytest.mark.anyio
async def test_disallowed_call_is_blocked_before_reaching_downstream() -> None:
    mock_server, call_log = build_mock_filesystem_server()
    policy = PolicyEngine()  # default policy.yaml: research-agent may only read_file under /data/public/**

    async with GatewayProxy(policy, {"filesystem": Client(mock_server)}) as proxy:
        gateway_server = build_gateway_server("research-agent", proxy)

        async with Client(gateway_server) as agent_client:
            result = await agent_client.call_tool(
                "filesystem.delete_file", {"path": "/data/public/report.txt"}
            )

    assert result.is_error is True
    assert "blocked by policy" in result.content[0].text  # type: ignore[union-attr]
    assert call_log == []  # the mock server was never actually invoked


@pytest.mark.anyio
async def test_allowed_call_reaches_downstream_and_returns_its_result() -> None:
    mock_server, call_log = build_mock_filesystem_server()
    policy = PolicyEngine()

    async with GatewayProxy(policy, {"filesystem": Client(mock_server)}) as proxy:
        gateway_server = build_gateway_server("research-agent", proxy)

        async with Client(gateway_server) as agent_client:
            result = await agent_client.call_tool(
                "filesystem.read_file", {"path": "/data/public/report.txt"}
            )

    assert result.is_error is False
    assert result.content[0].text == "Q1 numbers look good."  # type: ignore[union-attr]
    assert call_log == [("read_file", {"path": "/data/public/report.txt"})]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
