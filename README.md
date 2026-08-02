# The Guardian

A security & policy gateway for MCP-connected AI agents.

The Guardian sits between an AI agent and the MCP (Model Context Protocol) tool servers it calls. It enforces least-privilege policy on every tool call, scans tool *responses* for prompt-injection attempts before they reach the agent's context, logs a full audit trail, and exposes a dashboard for monitoring and policy configuration.

It's explicitly a proof of concept, not a production security product — see [PROJECT_SPEC.md](PROJECT_SPEC.md) §2 and [docs/threat-model.md](docs/threat-model.md)'s "Responsible use" section.

## Architecture

```mermaid
flowchart LR
    Agent["Agent (any MCP client)"] -->|"tools/call"| Gateway

    subgraph Gateway["The Guardian Gateway"]
        Policy["Policy engine\n(deny-by-default)"]
        Proxy["Proxy client"]
        Scanner["Injection scanner\n(scans the RESPONSE)"]
        Audit["Audit logger"]
    end

    Gateway -->|"if allowed"| Downstream["Real / mock downstream\nMCP server"]
    Downstream -->|"response"| Scanner
    Policy -.-> Audit
    Scanner -.-> Audit
    Audit --> DB[("SQLite\naudit.db")]

    DB --> App["FastAPI + NiceGUI\n(single process)"]
    App -->|"REST API"| API["/api/activity, /api/policies, /api/alerts"]
    App -->|"dashboard"| UI["Activity, Alerts,\nPolicy editor, Scan-test"]
```

From the agent's point of view, The Guardian **is** the MCP server it's talking to. Internally it's also an MCP *client* to the real tool servers, so every request and response passes through policy + scanning middleware before it goes anywhere.

## Quickstart

**Local (Python 3.11+):**

```bash
pip install -e "./gateway[dev]"
pip install -e "./app[dev]"

pytest gateway/tests app/tests          # 72 tests
ruff check gateway demo app
mypy gateway/theguardian app/theguardian_app

./demo/run_demo.sh                      # the staged injection scenario, spec §12
uvicorn theguardian_app.main:app --app-dir app   # dashboard at http://127.0.0.1:8000
```

**Docker:**

```bash
docker compose up --build
# dashboard:  http://127.0.0.1:8000
# gateway:    http://127.0.0.1:8765/mcp  (streamable HTTP)
```

Both containers share the same `policy.yaml` (bind-mounted from `gateway/theguardian/config/`) and the same SQLite audit log (a named volume) — editing policy through the dashboard takes effect in the running gateway container without a restart.

## Repository layout

- `gateway/` — the MCP gateway server, policy engine, injection scanner, and audit logger (`theguardian` package)
- `app/` — FastAPI REST API + NiceGUI dashboard (`theguardian_app` package)
- `demo/` — mock downstream MCP server and the staged injection scenario
- `scripts/` — `llm_judge_eval.py`, the opt-in heuristic-vs-LLM comparison (stretch goal, spec §14)
- `docs/` — [threat-model.md](docs/threat-model.md) (scanner rules mapped to OWASP's LLM Top 10) and [test-plan.md](docs/test-plan.md) (what's tested and how)

## Status

All four phases of `PROJECT_SPEC.md` §11 are built:

- [x] Phase 0 — repo scaffold
- [x] Phase 1 — core proxy + policy engine
- [x] Phase 2 — injection scanner + audit log
- [x] Phase 3 — API + dashboard
- [x] Phase 4 — Docker, CI, demo, docs

## What this project draws on

This started as a from-scratch build of `PROJECT_SPEC.md`, then became a deliberate synthesis of ASU coursework through junior year — each line below is an engineering decision this project actually needed, not a course requirement bolted on for the sake of it:

| Course | Where it shows up |
|---|---|
| CSE 365 (Information Assurance) / pwn.college | The injection scanner and [docs/threat-model.md](docs/threat-model.md) — the project's reason to exist |
| CSE 355 (Theory of Computation) + CSE 310 (Data Structures & Algorithms) | The scanner's rules are framed honestly as finite-automaton pattern matches, dispatched in a single pass per category rather than naive per-rule loops |
| IEE 380 (Probability & Statistics) | Risk scoring is a noisy-OR combination of independent rule weights, not a clipped sum — see the scoring model in the threat model doc — and `scripts/llm_judge_eval.py` reports precision/recall |
| FSE 294 (SQL) / CSE 412 (Databases) | `audit.py`'s SQLite schema — explicit indices, no unnormalized blobs |
| FSE 394 / DAT 301 (Python & R data analysis) | The dashboard's activity feed aggregates block-rate and top-denied-tools with real SQL `GROUP BY`, not a Python loop |
| CSE 360 (Software Engineering) | The whole phased build, one commit per unit, tests alongside code, CI on every push |
| CSE 464 (Software QA & Testing) | [docs/test-plan.md](docs/test-plan.md) categorizes the suite black-box/white-box and names what isn't covered yet |
| CSE 330 (Operating Systems) | Docker containerization as the actual isolation boundary between the gateway and the dashboard |
| CSE 301 (Computing Ethics) | The "Responsible use" section in the threat model doc |
| CSE 471 (Intro AI) | `scripts/llm_judge_eval.py` — the spec's stretch goal, comparing the heuristic scanner against an LLM judge |
| CSE 485 (Capstone) | The bar this was held to: something you'd actually show a sponsor, not a toy |
