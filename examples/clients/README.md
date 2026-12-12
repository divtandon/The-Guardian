# Connect your agent

First create a configuration with `guardian init` and check it with `guardian check`. Then pick the matching section.

Agents see each tool as `<server>__<tool>`, for example `filesystem__read_text_file`.

> Remove any direct connection to the servers you've put behind The Guardian. An agent that can still reach them directly isn't protected.

## Claude Code

```bash
claude mcp add guardian -- guardian run -c /full/path/guardian.yaml --agent my-agent
```

## Claude Desktop, Cursor and other apps that launch MCP servers

Add this to the app's MCP configuration file:

```json
{
  "mcpServers": {
    "guardian": {
      "command": "guardian",
      "args": ["run", "-c", "/full/path/guardian.yaml", "--agent", "my-agent"]
    }
  }
}
```

If the app can't find `guardian`, use the full path to it (`which guardian`, or `where guardian` on Windows).

## Your own agent, over HTTP

Run one gateway for several agents, each with its own token:

```bash
guardian token my-agent -c guardian.yaml     # prints the token once
guardian serve -c guardian.yaml
```

```python
import asyncio
import os

from mcp.client.client import Client
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client


async def main() -> None:
    headers = {"Authorization": f"Bearer {os.environ['GUARDIAN_TOKEN']}"}
    transport = streamable_http_client(
        "http://127.0.0.1:8765/mcp", http_client=create_mcp_http_client(headers=headers)
    )
    async with Client(transport) as agent:
        for tool in (await agent.list_tools()).tools:
            print(tool.name)


asyncio.run(main())
```

To accept connections from other machines, put a TLS-terminating reverse proxy in front: tokens sent over plain HTTP can be read on the way.

## Scan text without a gateway

```bash
guardian scan downloaded-page.txt     # exit code 0 = pass, 3 = flag, 4 = block
```

```python
from theguardian.scanner import scan

result = scan(text)
result.action      # "pass", "flag" or "block"
result.findings    # what matched, and the words that triggered it
```
