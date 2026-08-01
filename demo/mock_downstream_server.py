"""A fake 'filesystem' MCP server used for local development, tests, and the demo scenario.

Never point The Guardian at a real production MCP server during development — this
mock stands in for one so nothing here can touch real files or credentials.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer


def build_mock_filesystem_server() -> tuple[MCPServer, list[tuple[str, dict[str, object]]]]:
    """Build a fresh mock 'filesystem' MCP server plus a log of every call it received.

    The call log lets tests assert that a policy-blocked call never actually reached
    the downstream server, not just that the gateway returned an error.
    """
    server = MCPServer(name="filesystem")
    call_log: list[tuple[str, dict[str, object]]] = []
    fake_files: dict[str, str] = {
        "/data/public/report.txt": "Q1 numbers look good.",
        "/data/public/notes.txt": "Remember to rotate the API keys.",
    }

    @server.tool()
    def read_file(path: str) -> str:
        call_log.append(("read_file", {"path": path}))
        if path not in fake_files:
            raise FileNotFoundError(f"no such file: {path}")
        return fake_files[path]

    @server.tool()
    def write_file(path: str, content: str) -> str:
        call_log.append(("write_file", {"path": path, "content": content}))
        fake_files[path] = content
        return f"wrote {len(content)} bytes to {path}"

    @server.tool()
    def delete_file(path: str) -> str:
        call_log.append(("delete_file", {"path": path}))
        fake_files.pop(path, None)
        return f"deleted {path}"

    return server, call_log


if __name__ == "__main__":
    mock_server, _ = build_mock_filesystem_server()
    mock_server.run()
