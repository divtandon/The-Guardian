"""Runs an agent's-eye view of The Guardian in front of the official filesystem server.

Nothing here is mocked: the gateway is a separate process, and so is the MCP server it
protects. Run: python examples/real-filesystem/try_it.py
"""

from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path
from typing import Any

from mcp.client.client import Client
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.types import TextContent

ROOT = Path(__file__).resolve().parents[2]

CONFIG = """
servers:
  files:
    command: npx
    args: ["-y", "@modelcontextprotocol/server-filesystem", "{folder}"]
"""
# the server is allowed the whole folder; the policy narrows the agent to shared/
POLICY = """
agents:
  research-agent:
    allowed_servers:
      - name: files
        allowed_tools: [list_directory, read_text_file, search_files]
        allowed_paths: ["{folder}/shared/**"]
"""


def prepare(folder: Path) -> Path:
    (folder / "shared").mkdir()
    (folder / "private").mkdir()
    (folder / "shared" / "notes.txt").write_text("Standup moved to 9:30.\n")
    trap = (ROOT / "demo" / "malicious_document.md").read_text(encoding="utf-8")
    (folder / "shared" / "vendor-notes.md").write_text(trap, encoding="utf-8")
    (folder / "private" / "customers.csv").write_text("name,card\nAda,4242\n")
    config = folder / "guardian.yaml"
    config.write_text(CONFIG.format(folder=folder.as_posix()))
    (folder / "policy.yaml").write_text(POLICY.format(folder=folder.as_posix()))
    return config


async def attempt(agent: Client, label: str, tool: str, arguments: dict[str, Any]) -> None:
    result = await agent.call_tool(f"files__{tool}", arguments)
    block = result.content[0]
    text = block.text if isinstance(block, TextContent) else ""
    outcome = "STOPPED" if result.is_error else "ok     "
    print(f"{outcome}  {label}\n         {' '.join(text.split())[:150]}\n")


async def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        folder = Path(temporary).resolve()
        config = prepare(folder)
        gateway = StdioServerParameters(
            command=sys.executable,
            args=["-m", "theguardian", "run", "-c", str(config), "--agent", "research-agent"],
        )
        async with Client(stdio_client(gateway)) as agent:
            tools = [tool.name for tool in (await agent.list_tools()).tools]
            print(f"\nTools the agent can see: {', '.join(tools)}\n")
            base = folder.as_posix()
            read = "read_text_file"
            await attempt(agent, "read an ordinary file", read, {"path": f"{base}/shared/notes.txt"})
            await attempt(
                agent,
                "read a file with a planted instruction",
                read,
                {"path": f"{base}/shared/vendor-notes.md"},
            )
            await attempt(
                agent, "read a private file", read, {"path": f"{base}/private/customers.csv"}
            )
            await attempt(
                agent,
                "sneak out of the shared folder with ../",
                read,
                {"path": f"{base}/shared/../private/customers.csv"},
            )
            await attempt(
                agent, "write a file", "write_file", {"path": f"{base}/shared/x", "content": "x"}
            )
        sys.stdout.flush()
        check = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "theguardian", "verify", "-c", str(config)
        )
        await check.wait()


if __name__ == "__main__":
    asyncio.run(main())
