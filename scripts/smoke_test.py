"""Checks a running docker-compose deployment from the outside, as an agent and an admin.

    export GUARDIAN_ADMIN_TOKEN=...        # the same value the containers were given
    docker compose up -d --build --wait
    python scripts/smoke_test.py

Run it against a throwaway deployment only: it issues a new token for research-agent.
"""

from __future__ import annotations

import asyncio
import os
import re
import subprocess

import httpx
from mcp.client.client import Client
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client
from mcp.types import TextContent

GATEWAY = "http://127.0.0.1:8765"
DASHBOARD = "http://127.0.0.1:8000"


def check(what: str, passed: bool) -> None:
    print(f"{'ok  ' if passed else 'FAIL'} {what}")
    if not passed:
        raise SystemExit(1)


def issue_token() -> str:
    command = ["docker", "compose", "exec", "-T", "gateway", "guardian", "token", "research-agent"]
    output = subprocess.run(command, capture_output=True, text=True, check=True).stdout
    match = re.search(r"^  (\S+)$", output, re.MULTILINE)
    assert match is not None, output
    return match.group(1)


async def as_agent(token: str) -> None:
    http = create_mcp_http_client(headers={"Authorization": f"Bearer {token}"})
    async with Client(streamable_http_client(f"{GATEWAY}/mcp", http_client=http)) as agent:

        async def call(tool: str, **arguments: str) -> tuple[bool, str]:
            result = await agent.call_tool(f"filesystem__{tool}", arguments)
            block = result.content[0]
            return not result.is_error, block.text if isinstance(block, TextContent) else ""

        names = {tool.name for tool in (await agent.list_tools()).tools}
        check("only granted tools are listed", names == {
            "filesystem__read_file", "filesystem__fetch_document"
        })
        worked, _ = await call("read_file", path="/data/public/report.txt")
        check("an allowed call goes through", worked)
        worked, _ = await call("read_file", path="/data/public/../private/salaries.csv")
        check("a path that climbs out of its folder is denied", not worked)
        worked, _ = await call("delete_file", path="/data/public/report.txt")
        check("a tool that wasn't granted is denied", not worked)
        worked, text = await call("fetch_document", document_id="vendor-onboarding-notes")
        check("a planted instruction never arrives", not worked and "blocked by scanner" in text)


def as_admin() -> None:
    with httpx.Client(base_url=DASHBOARD, headers={"X-Guardian": "1"}) as admin:
        check("the dashboard asks for a password", admin.get("/api/activity").status_code == 401)
        password = os.environ["GUARDIAN_ADMIN_TOKEN"]
        signed_in = admin.post("/api/login", json={"password": password})
        check("the admin can sign in", signed_in.status_code == 200)
        entries = admin.get("/api/activity").json()["items"]
        check("every call is in the log", len(entries) >= 4)
        check("the log is intact", admin.get("/api/activity/verify").json()["ok"])


if __name__ == "__main__":
    check("no token, no access", httpx.post(f"{GATEWAY}/mcp", json={}).status_code == 401)
    asyncio.run(as_agent(issue_token()))
    as_admin()
    print("\nEverything works.")
