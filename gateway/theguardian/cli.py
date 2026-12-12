"""The `guardian` command: set up, run, and inspect a gateway."""

from __future__ import annotations

import argparse
import asyncio
import io
import logging
import os
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import uvicorn
from mcp.server.stdio import stdio_server
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from theguardian.audit import AuditLogger
from theguardian.policy import PolicyEngine, PolicyError
from theguardian.proxy import GatewayProxy
from theguardian.scanner import scan
from theguardian.server import build_gateway_server
from theguardian.settings import ConfigError, Settings, load_settings
from theguardian.tokens import RequireAgentToken, TokenStore

LOOPBACK = ("127.0.0.1", "localhost", "::1")

STARTER_CONFIG = """\
# The MCP servers behind the gateway. Agents connect to The Guardian, never to these.
servers:
  filesystem:
    command: npx
    args: ["-y", "@modelcontextprotocol/server-filesystem", "{folder}"]

  # A server that's already running somewhere. ${{NAME}} is read from the environment.
  # tickets:
  #   url: https://mcp.example.com/mcp
  #   headers:
  #     Authorization: "Bearer ${{TICKETS_TOKEN}}"
"""

STARTER_POLICY = """\
# Anything not listed here is denied. Edits apply on the next call, no restart needed.
agents:
  my-agent:
    allowed_servers:
      - name: filesystem
        allowed_tools: [list_directory, read_text_file, search_files]
        allowed_paths: ["{folder}/**"]
        max_calls_per_minute: 60
default_policy: deny
"""


def _proxy(settings: Settings) -> GatewayProxy:
    return GatewayProxy(
        PolicyEngine(settings.policy),
        settings.connect(),
        AuditLogger(settings.audit_log),
        timeout_seconds=settings.timeout_seconds,
    )


def command_init(args: argparse.Namespace) -> int:
    directory = Path(args.directory)
    folder = (directory / "shared").resolve().as_posix()
    files = {
        "guardian.yaml": STARTER_CONFIG.format(folder=folder),
        "policy.yaml": STARTER_POLICY.format(folder=folder),
    }
    clashes = [name for name in files if (directory / name).exists()]
    if clashes:
        print(f"Already in {directory}: {', '.join(clashes)}. Nothing was changed.")
        return 1
    (directory / "shared").mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (directory / name).write_text(text, encoding="utf-8")
    print(f"Created guardian.yaml, policy.yaml and a shared/ folder in {directory.resolve()}")
    print("Next: put a file in shared/, then run `guardian check`.")
    return 0


async def _check(settings: Settings) -> None:
    async with _proxy(settings) as proxy:
        for agent_id in proxy.policy.config.agents:
            tools = await proxy.list_tools(agent_id)
            print(f"\n{agent_id} can use {len(tools)} tool{'' if len(tools) == 1 else 's'}:")
            for server, tool in tools:
                print(f"  {server}: {tool.name}")


def command_check(args: argparse.Namespace) -> int:
    asyncio.run(_check(load_settings(args.config)))
    print("\nThe configuration is valid and every server started.")
    return 0


async def _run_stdio(settings: Settings, agent_id: str) -> None:
    async with _proxy(settings) as proxy:
        server = build_gateway_server(agent_id, proxy)
        async with stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())


def command_run(args: argparse.Namespace) -> int:
    asyncio.run(_run_stdio(load_settings(args.config), args.agent))
    return 0


async def _health(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


async def _serve(settings: Settings, host: str, port: int, agent_id: str | None) -> None:
    async with _proxy(settings) as proxy:
        app = build_gateway_server(agent_id, proxy).streamable_http_app(
            host=host,
            stateless_http=True,  # no session to steal: every request proves who it is
            custom_starlette_routes=[Route("/healthz", _health)],
        )
        if agent_id is None:
            app.add_middleware(
                RequireAgentToken,
                store=TokenStore(settings.tokens),
                open_paths=frozenset({"/healthz"}),
            )
        await uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="info")).serve()


def command_serve(args: argparse.Namespace) -> int:
    settings = load_settings(args.config)
    if args.agent and args.host not in LOOPBACK:
        print(
            "--agent turns token checks off, so it only works on this machine. Drop --agent "
            "and give each agent a token with `guardian token <agent>`.",
            file=sys.stderr,
        )
        return 2
    if not args.agent and not TokenStore(settings.tokens).agents():
        print(
            "No agent has a token yet, so every request will be refused. "
            "Create one with `guardian token <agent>`.",
            file=sys.stderr,
        )
    asyncio.run(_serve(settings, args.host, args.port, args.agent))
    return 0


def command_token(args: argparse.Namespace) -> int:
    settings = load_settings(args.config)
    store = TokenStore(settings.tokens)
    if args.revoke:
        print("Revoked." if store.revoke(args.agent) else f"'{args.agent}' has no token.")
        return 0
    if args.agent not in PolicyEngine(settings.policy).config.agents:
        print(f"Note: '{args.agent}' isn't in the policy yet, so every call will be denied.")
    print(f"Token for '{args.agent}' (shown once, replaces any earlier one):\n")
    print(f"  {store.issue(args.agent)}\n")
    return 0


def command_scan(args: argparse.Namespace) -> int:
    try:
        raw = sys.stdin.buffer.read() if args.file == "-" else Path(args.file).read_bytes()
    except OSError as error:
        raise ConfigError(f"can't read {args.file}: {error.strerror}") from error
    result = scan(raw.decode("utf-8", errors="replace"))
    print(f"{result.action.upper()}  risk {result.risk_score:.2f}")
    for finding in result.findings:
        hidden = "" if finding.found_in == "plain" else f" (hidden as {finding.found_in})"
        print(f"  {finding.category}{hidden}: {finding.evidence}")
    return {"pass": 0, "flag": 3, "block": 4}[result.action]


def command_verify(args: argparse.Namespace) -> int:
    path = Path(args.log) if args.log else Path(load_settings(args.config).audit_log)
    if not path.exists():
        raise ConfigError(f"no audit log at {path}")
    check = AuditLogger(path).verify()
    if not check.ok:
        print(f"CHANGED: the log was altered at or just before entry {check.broken_at}.")
        return 1
    print(f"Intact: {check.entries} entries, none edited, removed or reordered.")
    print(f"Last hash: {check.last_hash or '(empty log)'}")
    print("Keep that hash somewhere else to also detect entries cut from the end.")
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="guardian", description="A security gateway for AI agents that use MCP tools."
    )
    try:
        installed = version("theguardian-gateway")
    except PackageNotFoundError:
        installed = "unknown"
    parser.add_argument("--version", action="version", version=f"guardian {installed}")

    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument(
        "-c",
        "--config",
        default=os.environ.get("GUARDIAN_CONFIG", "guardian.yaml"),
        help="path to guardian.yaml (default: %(default)s)",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init", help="create a starter configuration")
    init.add_argument("directory", nargs="?", default=".")
    init.set_defaults(handler=command_init)

    check = commands.add_parser(
        "check", parents=[shared], help="validate everything and list what each agent can do"
    )
    check.set_defaults(handler=command_check)

    run = commands.add_parser(
        "run", parents=[shared], help="run over stdio, for apps that launch MCP servers themselves"
    )
    run.add_argument("--agent", required=True, help="the agent every call is made as")
    run.set_defaults(handler=command_run)

    serve = commands.add_parser("serve", parents=[shared], help="run as a network service")
    serve.add_argument("--host", default=os.environ.get("GUARDIAN_HOST", "127.0.0.1"))
    serve.add_argument("--port", type=int, default=int(os.environ.get("GUARDIAN_PORT", "8765")))
    serve.add_argument("--agent", help="skip tokens and treat every caller as this agent")
    serve.set_defaults(handler=command_serve)

    token = commands.add_parser("token", parents=[shared], help="issue or revoke an agent token")
    token.add_argument("agent")
    token.add_argument("--revoke", action="store_true")
    token.set_defaults(handler=command_token)

    scan_command = commands.add_parser("scan", help="scan a file, or - for standard input")
    scan_command.add_argument("file")
    scan_command.set_defaults(handler=command_scan)

    verify = commands.add_parser(
        "verify", parents=[shared], help="check that the audit log hasn't been altered"
    )
    verify.add_argument("--log", help="path to an audit database (default: from the config)")
    verify.set_defaults(handler=command_verify)
    return parser


def main(argv: list[str] | None = None) -> int:
    # stdout belongs to the MCP protocol in stdio mode, so logs always go to stderr
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")  # a Windows console may not be UTF-8
    args = _parser().parse_args(argv)
    try:
        return int(args.handler(args))
    except (ConfigError, PolicyError) as error:
        print(f"guardian: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
