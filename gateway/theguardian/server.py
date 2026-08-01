"""The MCP server an agent connects to. Every tools/call request is routed through
`GatewayProxy`, so policy is evaluated before anything is forwarded downstream.

Tool names exposed to the agent are qualified as "<downstream-server>.<tool>" so a
`tools/call` carries enough information for the proxy to know which policy to check
and which downstream connection to use.
"""

from __future__ import annotations

import mcp.types as types
from mcp.server.lowlevel import Server
from mcp.server.lowlevel.server import ServerRequestContext

from theguardian.proxy import GatewayProxy


def build_gateway_server(agent_id: str, proxy: GatewayProxy) -> Server[None]:
    """Build the gateway's MCP server, scoped to a single agent identity."""

    async def on_list_tools(
        ctx: ServerRequestContext[None],
        params: types.PaginatedRequestParams | None,
    ) -> types.ListToolsResult:
        tools: list[types.Tool] = []
        for server_name, client in proxy.downstream.items():
            downstream_tools = await client.list_tools()
            for tool in downstream_tools.tools:
                tools.append(tool.model_copy(update={"name": f"{server_name}.{tool.name}"}))
        return types.ListToolsResult(tools=tools)

    async def on_call_tool(
        ctx: ServerRequestContext[None],
        params: types.CallToolRequestParams,
    ) -> types.CallToolResult:
        server_name, sep, tool_name = params.name.partition(".")
        if not sep:
            return types.CallToolResult(
                content=[
                    types.TextContent(
                        type="text",
                        text=(
                            f"malformed tool name '{params.name}', "
                            "expected '<server>.<tool>'"
                        ),
                    )
                ],
                is_error=True,
            )
        return await proxy.call_tool(agent_id, server_name, tool_name, params.arguments or {})

    return Server(
        name="the-guardian",
        title="The Guardian",
        instructions="Security gateway enforcing least-privilege policy on MCP tool calls.",
        on_list_tools=on_list_tools,
        on_call_tool=on_call_tool,
    )
