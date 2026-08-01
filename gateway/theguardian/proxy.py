"""Proxy client: checks policy, then forwards allowed tool calls to the real downstream
MCP server. This is the enforcement point — the response never reaches the agent
without passing through here first.
"""

from __future__ import annotations

from contextlib import AsyncExitStack
from types import TracebackType
from typing import Any

from mcp.client.client import Client
from mcp.types import CallToolResult, TextContent

from theguardian.policy import PolicyEngine


class GatewayProxy:
    """Wraps a set of downstream `Client`s behind a single policy-gated `call_tool`.

    Use as an async context manager so every downstream connection opens and closes
    together with the proxy's own lifetime.
    """

    def __init__(self, policy: PolicyEngine, downstream: dict[str, Client]) -> None:
        self.policy = policy
        self.downstream = downstream
        self._stack = AsyncExitStack()

    async def __aenter__(self) -> GatewayProxy:
        for client in self.downstream.values():
            await self._stack.enter_async_context(client)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self._stack.__aexit__(exc_type, exc, tb)

    async def call_tool(
        self,
        agent_id: str,
        server: str,
        tool: str,
        arguments: dict[str, Any] | None = None,
    ) -> CallToolResult:
        arguments = arguments or {}

        decision = self.policy.is_allowed(agent_id, server, tool, arguments)
        if not decision.allowed:
            return CallToolResult(
                content=[TextContent(type="text", text=f"blocked by policy: {decision.reason}")],
                is_error=True,
            )

        client = self.downstream.get(server)
        if client is None:
            return CallToolResult(
                content=[
                    TextContent(
                        type="text", text=f"no downstream connection for server '{server}'"
                    )
                ],
                is_error=True,
            )

        return await client.call_tool(tool, arguments)
