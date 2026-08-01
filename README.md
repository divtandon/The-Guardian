# The Guardian

A security & policy gateway for MCP-connected AI agents.

The Guardian sits between an AI agent and the MCP (Model Context Protocol) tool servers it calls. It enforces least-privilege policy on every tool call, scans tool *responses* for prompt-injection attempts before they reach the agent's context, logs a full audit trail, and exposes a dashboard for monitoring and policy configuration.

See [PROJECT_SPEC.md](PROJECT_SPEC.md) for the full architecture, build plan, and design rationale.

## Status

Under active development, following the phased build plan in `PROJECT_SPEC.md` §11:

- [x] Phase 0 — repo scaffold
- [ ] Phase 1 — core proxy + policy engine
- [ ] Phase 2 — injection scanner + audit log
- [ ] Phase 3 — API + dashboard
- [ ] Phase 4 — Docker, CI, demo, docs

## Repository layout

- `gateway/` — the MCP gateway server, policy engine, and injection scanner (`theguardian` package)
- `app/` — FastAPI + NiceGUI dashboard
- `demo/` — mock downstream MCP server and staged demo scenario
- `docs/` — threat model mapping scanner rules to known threat categories
