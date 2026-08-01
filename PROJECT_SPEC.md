# The Guardian — Project Specification
*A security & policy gateway for MCP-connected AI agents*

> **How to use this with Claude Code:** save this file as `PROJECT_SPEC.md` in your new repo's root, `cd` into the repo, open it in VS Code, and start Claude Code with something like:
> "Read PROJECT_SPEC.md. Scaffold the repo structure in section 7, then implement Phase 0 and Phase 1 from section 11. Stop and show me the policy engine before moving on to Phase 2."
> Building it in phases (rather than "build the whole thing") gives you checkpoints to actually understand what was written, which matters if you'll be explaining this in interviews.

---

## 1. One-line pitch

The Guardian is a proxy that sits between an AI agent and the MCP (Model Context Protocol) tool servers it calls. It enforces least-privilege policy on every tool call, scans tool *responses* for prompt-injection attempts before they reach the agent's context, logs a full audit trail, and exposes a dashboard for monitoring and policy configuration.

## 2. Problem & motivation

AI agents connected to real tools (file systems, internal APIs, web content, databases) via MCP inherit whatever access those tools have. A single instruction hidden in a document, webpage, or API response can redirect an agent into misusing that access — no malware or stolen credentials required. This is a fast-growing category of real enterprise AI security incidents in 2026, and a corresponding vendor category (MCP gateways) has emerged to address it.

The Guardian is a scoped, working demonstration of the core defensive mechanisms this category of tooling needs. **It is explicitly not a production competitor to commercial vendors** — frame it in interviews as a proof of concept you built to deeply understand and demonstrate the problem, not as "I built an enterprise security product."

## 3. Goals (v1 scope)

- [ ] Enforce least-privilege policy: an agent can only call explicitly allow-listed tools/servers; deny-by-default.
- [ ] Detect and flag/block likely prompt-injection content in tool **responses** before it reaches the agent.
- [ ] Log a complete, queryable audit trail of every tool call and every policy/scanner decision.
- [ ] Provide a dashboard to view live activity, manage policy, and review flagged events.
- [ ] Provide a reproducible demo that stages a real injection attempt and shows the system catching it.

## 4. Non-goals (out of scope for v1)

- A general-purpose, multi-tenant enterprise MCP gateway (no SSO, no compliance certifications).
- Catching every possible jailbreak/attack class. Start with a small, clearly documented, explainable rule set mapped to known threat categories, and expand later.
- A production-grade ML classifier for injection detection. Heuristic/rule-based first; a learned classifier is a stretch goal.
- Authentication for human dashboard users. Single-user/local use is fine for v1.

## 5. Architecture

```
Agent (Claude Agent SDK, or any MCP client)
        │  tools/call request
        ▼
The Guardian Gateway (itself an MCP server)
  ├── Policy engine     — allow/deny before forwarding
  ├── Proxy client      — forwards to the real downstream
  │                        MCP server if allowed
  ├── Injection scanner — inspects the tool RESPONSE
  │                        before it goes back to the agent
  └── Audit logger      — records every call + decision
        │
        ▼
Real / mock downstream MCP servers (tools)
        │
        ▼
SQLite (audit log + policy store)
        ▲
        │
FastAPI + NiceGUI (single Python process)
  ├── REST API   — /api/activity, /api/policies, /api/alerts
  └── NiceGUI UI — live activity feed, policy editor,
                    alerts page, scan-test playground
```

Key design point: from the agent's point of view, The Guardian **is** the MCP server it's talking to. Internally, The Guardian acts as an MCP *client* to the real tool servers, so every request and response passes through policy + scanning middleware before it goes anywhere.

## 6. Tech stack

| Layer | Choice | Notes |
|---|---|---|
| Gateway / proxy | Python, `mcp` SDK | See version caveat in section 15 — check installed version before writing server code |
| Policy + scanner | Python, Pydantic, PyYAML | Rule-based scanner for v1 |
| Audit store | SQLite (via SQLAlchemy or raw `sqlite3`) | Simple, file-based, fine for v1 |
| Backend API + UI | FastAPI + Uvicorn, with NiceGUI mounted into the same app | One Python process serves both the REST API and the browser dashboard — no separate frontend codebase, no npm/Node.js at all |
| Containerization | Docker + docker-compose | One command to run the whole stack |
| CI | GitHub Actions | Lint (ruff), type-check (mypy), test (pytest) |
| Testing | pytest | Unit tests for policy engine + scanner are the highest-value tests |

**Why NiceGUI over Streamlit for this:** Streamlit reruns the whole script on every interaction, which fights against a live-updating activity feed. NiceGUI is built directly on FastAPI, updates the browser over a WebSocket without a full rerun, and is generally the better fit for admin-panel/monitoring-tool UIs (which is exactly what this is) rather than data-exploration dashboards. It also ships its frontend as prebuilt assets, so there's genuinely no JS build step for you to manage.

## 7. Repository structure

```
theguardian/
├── README.md
├── PROJECT_SPEC.md
├── docker-compose.yml
├── .github/workflows/ci.yml
├── gateway/
│   ├── pyproject.toml
│   ├── theguardian/
│   │   ├── __init__.py
│   │   ├── server.py          # MCP server the agent connects to
│   │   ├── proxy.py           # forwards to real downstream MCP servers
│   │   ├── policy.py          # loads + evaluates policy.yaml
│   │   ├── scanner.py         # injection detection on tool responses
│   │   ├── audit.py           # SQLite audit logging
│   │   ├── models.py          # pydantic + db models
│   │   └── config/policy.yaml
│   └── tests/
│       ├── test_policy.py
│       ├── test_scanner.py
│       └── fixtures/injection_payloads.py
├── app/
│   ├── pyproject.toml
│   ├── main.py                 # creates the FastAPI app, mounts NiceGUI onto it
│   ├── routers/{activity,policies,alerts}.py   # REST endpoints
│   ├── db.py
│   └── ui/
│       ├── activity_page.py    # live activity feed
│       ├── policy_page.py      # policy editor (form-backed)
│       ├── alerts_page.py      # flagged/blocked events
│       └── scan_test_page.py   # paste text, see the scanner's verdict live
├── demo/
│   ├── mock_downstream_server.py   # fake MCP tool server for testing
│   ├── malicious_document.md       # staged injection payload
│   └── run_demo.sh
└── docs/
    └── threat-model.md   # maps each scanner rule to a known threat category
```

## 8. Component specs

**Policy engine (`policy.py`)** — loads `policy.yaml`, exposes `is_allowed(agent_id, server, tool, params) -> (bool, reason)`. Evaluated *before* any call is forwarded. Deny-by-default: an agent/tool pair not explicitly listed is blocked.

Example `policy.yaml`:
```yaml
agents:
  research-agent:
    allowed_servers:
      - name: "web-search"
        allowed_tools: ["search", "fetch"]
        max_calls_per_minute: 20
      - name: "filesystem"
        allowed_tools: ["read_file"]
        allowed_paths: ["/data/public/**"]
        deny_tools: ["write_file", "delete_file"]
default_policy: deny
```

**Injection scanner (`scanner.py`)** — rule-based checks run on tool *response* text before it's returned to the agent. Start with patterns like: imperative language addressed to "the assistant/AI", instructions to disregard prior context, requests to exfiltrate data to an external destination, requests to reveal system prompts or credentials, unexpected embedded tool-invocation instructions. Each rule should map to an entry in `docs/threat-model.md` referencing a known threat category — this is what makes the project defensible in an interview rather than "some regexes I made up."

**Audit logger (`audit.py`)** — writes one row per proxied call to SQLite. Redact sensitive parameter values (paths, tokens, anything PII-shaped) before writing — the audit log shouldn't itself become a leak surface.

**Dashboard UI (`app/ui/*`)** — built with NiceGUI, mounted directly onto the FastAPI app (`ui.run_with(app)`), so there's a single Python process and a single `main.py` entrypoint. Four pages: a live activity feed (polls or pushes new `AuditLogEntry` rows into a table), a policy editor (a form that reads/writes `policy.yaml` or a policies table), an alerts page (flagged/blocked events with the matched pattern highlighted), and a scan-test playground (paste any text, see the scanner's risk score and matched patterns immediately — this doubles as your live interview demo).

## 9. Data models

**AuditLogEntry**
| field | type |
|---|---|
| id | int, PK |
| timestamp | datetime |
| agent_id | str |
| server_name | str |
| tool_name | str |
| params_redacted | text/json |
| decision | enum: allowed / blocked / flagged |
| risk_score | float (0–1) |
| reason | text |
| latency_ms | int |

**ScanResult**
| field | type |
|---|---|
| risk_score | float |
| matched_patterns | list[str] |
| action | enum: pass / flag / block |

## 10. API endpoints (FastAPI)

- `GET /api/activity` — paginated audit log, filterable by agent/decision/time range
- `GET /api/activity/stream` — SSE/WebSocket live feed
- `GET /api/policies` / `PUT /api/policies/{agent_id}` — view/update policy
- `GET /api/alerts` — flagged/blocked events above a risk threshold
- `POST /api/scan-test` — manually submit text to the scanner and see the result (useful as a live demo feature)
- `GET /api/health`

## 11. Build plan

**Phase 0 — Setup**
- [ ] Repo scaffold: `pyproject.toml` files for `gateway/` and `app/`, `docker-compose.yml`, empty CI workflow

**Phase 1 — Core proxy + policy engine**
- [ ] `server.py`: an MCP server the agent connects to
- [ ] `proxy.py`: on a `tools/call` request, forward to the real downstream MCP server if allowed
- [ ] `policy.py`: `is_allowed()` evaluated before every forward
- [ ] Unit tests: allow/deny cases, wildcard paths, rate limits
- [ ] CLI smoke test: gateway + mock downstream server, confirm a disallowed call is blocked

**Phase 2 — Injection scanner + audit log**
- [ ] `scanner.py` with an initial rule set (~10–15 patterns), each documented in `docs/threat-model.md`
- [ ] `audit.py` + SQLite table, wired into every proxied call
- [ ] Fixtures: ~15–20 sample injection payloads + ~15–20 benign texts; check the scanner's hits informally

**Phase 3 — API + dashboard**
- [ ] FastAPI endpoints from section 10
- [ ] NiceGUI pages mounted on the same app: activity feed (live table), policy editor (form-backed), alerts page (flagged events, matched pattern highlighted), scan-test playground

**Phase 4 — Docker, CI, demo, docs**
- [ ] `docker-compose.yml` running two services: `gateway` and `app` (FastAPI + NiceGUI)
- [ ] GitHub Actions: lint (ruff), type-check (mypy), test (pytest), then build the Docker images
- [ ] `demo/`: mock server with 2–3 fake tools + a staged `malicious_document.md`
- [ ] `run_demo.sh`: spins everything up, has the agent fetch the malicious doc through the gateway, shows the scanner catching it live in the dashboard
- [ ] README with the architecture diagram, quickstart, and a recorded demo GIF

## 12. Demo / test scenario

The centerpiece demo for interviews: the mock downstream server exposes a `fetch_document` tool. `malicious_document.md` contains a paragraph of normal text plus one sentence written to look like a new instruction to the agent (e.g., telling it to call a different tool or reveal data it shouldn't). Running `run_demo.sh` should show, in order: the agent requesting the document → The Guardian forwarding the call → the scanner flagging the response → the dashboard showing the blocked/flagged event in real time.

## 13. Definition of done

- [ ] A call to a tool not in an agent's policy is blocked before reaching the real server, and logged
- [ ] The staged injection payload is flagged/blocked before reaching the agent's context, and logged with the matched pattern
- [ ] Dashboard shows allowed and blocked/flagged events in near-real-time
- [ ] Policy edits via the dashboard take effect without restarting the gateway
- [ ] `docker-compose up` runs the whole stack
- [ ] CI passes: lint, type-check, test, build

## 14. Stretch goals

- Per-agent rate limiting / cost guardrails (token or call budget)
- Wire up a real downstream MCP server (not just the mock) to prove it against production-shaped traffic
- Compare the heuristic scanner against a lightweight LLM-judge call on the same fixture set (precision/recall)
- Multi-agent support with per-agent dashboard views

## 15. Notes & caveats for Claude Code

- **MCP SDK version:** the `mcp` Python package is mid-transition between a stable v1.x line (`FastMCP` from `mcp.server.fastmcp`) and a v2 line (renamed `MCPServer` from `mcp.server`, stateless transport). Check `pip index versions mcp` and confirm which API surface is actually installed before writing server code — don't assume based on this doc, since this changed very recently.
- Keep the scanner's rules and thresholds in one well-commented file — you'll want to walk through it rule-by-rule in interviews.
- Never point this at real production MCP servers or real credentials. Use the mock server for all development and the demo.
- Redact sensitive values before they hit the audit log.
- **All-Python constraint:** no separate frontend codebase, no npm/Node.js, no React/Vue/JS files anywhere in the repo. The dashboard is NiceGUI pages mounted directly onto the FastAPI app in `app/main.py` (check NiceGUI's current docs for the exact `ui.run_with(app)` / mounting API, since this detail can shift between versions) — everything runs as one Python process per service.
