# The Guardian

Hey — I'm Divyanshu, a CS junior at ASU. This is a security gateway for MCP-connected AI agents, and it's the project I built to actually understand a problem I kept reading about instead of just nodding along to it: an agent hooked up to real tools (a filesystem, an API, a webpage) inherits whatever access those tools have, and a single sentence hidden in a document it fetches can quietly redirect it into misusing that access. No stolen credentials, no malware, just text.

The Guardian sits between an agent and the MCP tool servers it calls. Every tool call goes through a deny-by-default policy check before it's forwarded anywhere, and every tool *response* gets scanned for injection attempts before the agent ever sees it. Everything gets logged, and there's a dashboard to watch it happen and tune policy live.

To be upfront: this is a proof of concept I built to learn the problem deeply and show that I understand it, not something I'm pitching as a production security product. There are real commercial MCP gateways doing this at scale — I'm not competing with them. See `PROJECT_SPEC.md` §2 and the "Responsible use" note in `docs/threat-model.md` if you want the full framing.

## How it fits together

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

From the agent's side, The Guardian just *is* the MCP server it's talking to. Behind the scenes it's also an MCP client to the real tool servers, so nothing goes out or comes back without passing through policy and scanning first.

## Running it

**Locally (Python 3.11+):**

```bash
pip install -e "./gateway[dev]"
pip install -e "./app[dev]"

pytest gateway/tests app/tests          # 72 tests, all green as of this writing
ruff check gateway demo app
mypy gateway/theguardian app/theguardian_app

./demo/run_demo.sh                      # watch the injection get caught, step by step
uvicorn theguardian_app.main:app --app-dir app   # dashboard at http://127.0.0.1:8000
```

**Or with Docker, if you just want to see it running:**

```bash
docker compose up --build
# dashboard:  http://127.0.0.1:8000
# gateway:    http://127.0.0.1:8765/mcp  (streamable HTTP)
```

Both containers point at the same `policy.yaml` (bind-mounted, not baked into either image) and the same SQLite audit log. I tested this specifically — edit an agent's policy from the dashboard while the gateway container is running, and it picks it up on the next call, no restart. That was one of the harder pieces to get right and I'm kind of proud of it.

## What's in here

- `gateway/` — the MCP gateway itself: policy engine, injection scanner, audit logger (`theguardian` package)
- `app/` — the FastAPI + NiceGUI dashboard (`theguardian_app` package)
- `demo/` — a mock downstream server and the staged injection scenario I use to show this actually works
- `scripts/llm_judge_eval.py` — an optional side-by-side comparison of my heuristic scanner against an LLM judge, precision/recall and all
- `docs/threat-model.md` — every scanner rule, why it exists, and what it maps to in OWASP's LLM Top 10
- `docs/test-plan.md` — an honest accounting of what's tested and what still isn't

## Where it stands

All four phases from my original build plan (`PROJECT_SPEC.md` §11) are done:

- [x] Phase 0 — repo scaffold
- [x] Phase 1 — core proxy + policy engine
- [x] Phase 2 — injection scanner + audit log
- [x] Phase 3 — API + dashboard
- [x] Phase 4 — Docker, CI, demo, docs

## Why it looks the way it does

I didn't want this to be a tutorial clone of some gateway pattern I found online. Once the core spec was working, I went back through and made sure the harder design decisions actually reflected what I've learned at ASU so far, instead of just picking the first approach that worked:

- **CSE 365 (Information Assurance), which runs on pwn.college** — this is the whole reason the project exists. The scanner and the threat model in `docs/threat-model.md` are basically me applying that class to a problem nobody assigned me.
- **CSE 355 (Theory of Computation) and CSE 310 (Data Structures & Algorithms)** — the scanner's rules are, honestly, just finite-automaton pattern matching, and I wrote the doc to say that plainly instead of hiding it behind "AI security" language. Rules run in one pass per category, not a naive loop per rule.
- **IEE 380 (Probability & Statistics)** — the risk score isn't a bag of if-statements. It's a noisy-OR combination of independent rule weights, which is a real way to combine weak evidence, not just clipping a sum at 1.0. `scripts/llm_judge_eval.py` reports precision and recall for the same reason — that's the actual vocabulary for judging a classifier.
- **FSE 294 (SQL) and CSE 412 (Databases)** — the audit log schema has real indices and isn't just a JSON blob dumped into a table.
- **FSE 394 and DAT 301 (data analysis in Python and R)** — the dashboard's activity feed computes block-rate and top-denied-tools with actual SQL aggregation, not a Python loop pretending to be one.
- **CSE 360 (Software Engineering)** — the whole thing was built one commit per unit, tests next to the code that needs them, CI on every single push. Not because a rubric said so — because that's genuinely how I'd want to hand this off to someone.
- **CSE 464 (Software QA and Testing), which I'm in right now** — `docs/test-plan.md` isn't just "we have tests." It splits black-box from white-box and says outright what isn't covered yet.
- **CSE 330 (Operating Systems)** — Docker isn't just "it runs in a container" here; it's the actual process isolation boundary between the gateway and the dashboard, and I mean that specifically, not as a buzzword.
- **CSE 301 (Computing Ethics)** — the "Responsible use" section in the threat model doc isn't boilerplate. I wrote it because a security tool that nobody can inspect isn't one you should trust, and I wanted that stated, not implied.
- **CSE 471 (Intro AI), also in progress** — `scripts/llm_judge_eval.py` is me actually testing the assumption that a heuristic scanner is "good enough" against a real learned judge, instead of just asserting it.
- **CSE 485 (Capstone), which starts for real this semester** — this is the bar I held the whole thing to: would I actually be comfortable showing this to a sponsor, not just turning it in.

If you made it this far — thanks for reading. Open an issue or reach out if something looks off; I'd genuinely like to know.
