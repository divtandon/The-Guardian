# Deploying The Guardian

There are two pieces. The **gateway** sits between your agents and their MCP servers. The
**dashboard** shows what happened and edits the access policy. The gateway works without
the dashboard.

| I want to | Go to |
|---|---|
| Put a public demo online for free | [Public demo on Render](#public-demo-on-render) |
| Try both pieces on my machine | [Docker Compose](#docker-compose) |
| Protect an agent on my own computer | [Connect a client](../examples/clients/README.md) |
| Run it for a team | [Before real use](#before-real-use) |

## Public demo on Render

The demo is the dashboard alone, read-only, filled with a staged day of activity. (Visitors
can add one kind of entry, by analyzing a company from a fixed list, up to a limit.) It holds
no secrets and connects to nothing.

1. Sign in at [dashboard.render.com](https://dashboard.render.com) with GitHub.
2. Choose **New**, then **Blueprint**, and pick this repository. Render reads
   [render.yaml](../render.yaml).
3. Choose **Apply**. The first build takes a few minutes.

On the free plan the service sleeps when nobody is using it, so the first visit after a
quiet spell is slow. Open it yourself shortly before showing it to someone.

## Docker Compose

```bash
export GUARDIAN_ADMIN_TOKEN="$(openssl rand -hex 24)"   # the dashboard password
docker compose up -d --build --wait
docker compose exec gateway guardian token research-agent
```

The last command prints the agent's token once. The dashboard is at
<http://127.0.0.1:8000> and the gateway at `http://127.0.0.1:8765/mcp`. Agents send the token
as `Authorization: Bearer <token>`.

It starts with a stand-in MCP server that has made-up files, so nothing real is at risk.
`python scripts/smoke_test.py` checks the whole path. To connect your own servers, edit
[docker/config/guardian.yaml](../docker/config/guardian.yaml) and
[docker/config/policy.yaml](../docker/config/policy.yaml), then run
`docker compose restart gateway`. Later policy edits need no restart.

The gateway image has Python but not Node.js. Connect servers that start with `npx` by URL,
or build your own image on top of this one with Node.js installed.

**Coming from version 0.1?** The containers no longer run as root, so they can't write to the
old data volume. Copy anything you need out of it, then remove it with
`docker compose down -v`. That deletes the old audit log.

## Before real use

This is an early prototype without an outside security audit. If you put it in front of real
tools anyway:

- **Make it the only route.** The gateway can only check calls that pass through it. Agents
  shouldn't hold credentials for, or have network access to, the servers behind it.
- **Use HTTPS.** Both services speak plain HTTP and Compose publishes them on this machine
  only. Put a reverse proxy with a certificate in front before opening them to a network.
- **Set `GUARDIAN_AUDIT_KEY`** to a random value kept outside the server, the same one for both
  containers. Without it, someone who can write to the log can also rebuild its hash chain.
- **Give each agent its own token**, and revoke it with
  `guardian token <agent> --revoke`.
- **Back up `/data`.** It holds the audit log and the token hashes.
- **Run one gateway.** Rate limits are counted in memory, so a second copy would double them.

## Settings

| Variable | Used by | Meaning |
|---|---|---|
| `GUARDIAN_ADMIN_TOKEN` | dashboard | Password for signing in. Without it, only this machine can connect. |
| `GUARDIAN_DEMO` | dashboard | `1` runs the public read-only demo and ignores real data. |
| `GUARDIAN_CONFIG` | gateway | Path to `guardian.yaml`. |
| `GUARDIAN_POLICY_PATH` | both | Path to `policy.yaml`. |
| `GUARDIAN_DB_PATH` | both | Path to the audit log. |
| `GUARDIAN_TOKENS_PATH` | gateway | Path to the file of token hashes. |
| `GUARDIAN_AUDIT_KEY` | both | Key for the log's hash chain. |
| `GUARDIAN_HOST`, `GUARDIAN_PORT` | gateway | Where it listens. The default is `127.0.0.1:8765`. |
