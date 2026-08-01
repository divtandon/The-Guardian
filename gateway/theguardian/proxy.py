"""Proxy client: checks policy, forwards allowed tool calls to the real downstream
MCP server, scans the response, and logs the outcome. This is the enforcement point —
nothing reaches the agent without passing through here first.
"""

from __future__ import annotations

import time
from contextlib import AsyncExitStack
from types import TracebackType
from typing import Any, Self

from mcp.client.client import Client
from mcp.types import CallToolResult, TextContent

from theguardian.audit import AuditLogger
from theguardian.policy import PolicyEngine
from theguardian.scanner import scan


def _extract_text(result: CallToolResult) -> str:
    return "\n".join(block.text for block in result.content if isinstance(block, TextContent))


class GatewayProxy:
    """Wraps a set of downstream `Client`s behind a single policy-gated `call_tool`.

    Use as an async context manager so every downstream connection opens and closes
    together with the proxy's own lifetime. `audit` is optional — omit it (e.g. in
    tests that don't care about the log) and calls simply aren't recorded.
    """

    def __init__(
        self,
        policy: PolicyEngine,
        downstream: dict[str, Client],
        audit: AuditLogger | None = None,
    ) -> None:
        self.policy = policy
        self.downstream = downstream
        self.audit = audit
        self._stack = AsyncExitStack()

    async def __aenter__(self) -> Self:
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

    def _log(
        self,
        *,
        agent_id: str,
        server: str,
        tool: str,
        arguments: dict[str, Any],
        decision: str,
        risk_score: float,
        reason: str,
        started_at: float,
    ) -> None:
        if self.audit is None:
            return
        self.audit.log(
            agent_id=agent_id,
            server_name=server,
            tool_name=tool,
            params=arguments,
            decision=decision,  # type: ignore[arg-type]
            risk_score=risk_score,
            reason=reason,
            latency_ms=int((time.monotonic() - started_at) * 1000),
        )

    async def call_tool(
        self,
        agent_id: str,
        server: str,
        tool: str,
        arguments: dict[str, Any] | None = None,
    ) -> CallToolResult:
        arguments = arguments or {}
        started_at = time.monotonic()

        policy_decision = self.policy.is_allowed(agent_id, server, tool, arguments)
        if not policy_decision.allowed:
            self._log(
                agent_id=agent_id,
                server=server,
                tool=tool,
                arguments=arguments,
                decision="blocked",
                risk_score=0.0,
                reason=policy_decision.reason,
                started_at=started_at,
            )
            return CallToolResult(
                content=[
                    TextContent(type="text", text=f"blocked by policy: {policy_decision.reason}")
                ],
                is_error=True,
            )

        client = self.downstream.get(server)
        if client is None:
            reason = f"no downstream connection configured for server '{server}'"
            self._log(
                agent_id=agent_id,
                server=server,
                tool=tool,
                arguments=arguments,
                decision="blocked",
                risk_score=0.0,
                reason=reason,
                started_at=started_at,
            )
            return CallToolResult(content=[TextContent(type="text", text=reason)], is_error=True)

        result = await client.call_tool(tool, arguments)
        scan_result = scan(_extract_text(result))

        if scan_result.action == "block":
            reason = f"response blocked by scanner: {', '.join(scan_result.matched_patterns)}"
            self._log(
                agent_id=agent_id,
                server=server,
                tool=tool,
                arguments=arguments,
                decision="blocked",
                risk_score=scan_result.risk_score,
                reason=reason,
                started_at=started_at,
            )
            return CallToolResult(content=[TextContent(type="text", text=reason)], is_error=True)

        if scan_result.action == "flag":
            reason = f"response flagged by scanner: {', '.join(scan_result.matched_patterns)}"
            self._log(
                agent_id=agent_id,
                server=server,
                tool=tool,
                arguments=arguments,
                decision="flagged",
                risk_score=scan_result.risk_score,
                reason=reason,
                started_at=started_at,
            )
            return result

        self._log(
            agent_id=agent_id,
            server=server,
            tool=tool,
            arguments=arguments,
            decision="allowed",
            risk_score=scan_result.risk_score,
            reason="allowed",
            started_at=started_at,
        )
        return result
