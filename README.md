![The Guardian: bridge the power of AI with the safety of control.](app/theguardian_app/static/images/preview.jpg)

# The Guardian

**A security gateway for AI agents that use MCP tools.** One sentence hidden in an email, a web
page or a file can tell an agent to leak your data. The Guardian stands between your agents and
their tools, and checks every call and every reply.

**[Try the live demo](https://the-guardian-lmld.onrender.com)** (it may take up to a minute to wake up)

![The scan test page. A product review with a hidden instruction to fetch a confidential file has been blocked.](docs/images/scanner.png)

*The review on the left is from a public research dataset. Halfway through, it asks the agent to
fetch a confidential file and email it out.*

## What it does

1. **Who is asking?** Each agent has its own token.
2. **Is it allowed?** Anything you haven't granted is denied, down to the tool and the folder.
   Agents aren't even shown tools they can't use.
3. **Is a secret leaving?** Calls carrying an API key or private key are stopped.
4. **What came back?** Replies are scanned for planted instructions, including encoded and
   invisible ones. Clear attacks are blocked, and doubtful ones arrive with a warning.
5. **Is it on record?** Every decision is logged with its reason, in a log that shows if someone
   edits it.

```mermaid
flowchart LR
    Agent["Your agent"] -->|call| Policy
    subgraph Guardian["The Guardian"]
        Policy["Token, policy,<br>secrets, limits"]
        Scanner["Scanner"]
        Log[("Audit log")]
    end
    Policy -->|if allowed| Server["MCP servers"]
    Server -->|reply| Scanner
    Scanner -->|if clean| Agent
    Policy -.-> Log
    Scanner -.-> Log
    Log --> Dashboard
```

## Does it work?

I tested the scanner on 372 attacks and 2,224 harmless texts from public datasets, all kept out of
training.

| | Attacks caught | False alarms |
|---|---|---|
| Keyword rules alone | 12.9% | 0.0% |
| **The Guardian** | **88.2%** | **2.2%** |

Those attacks were new to it, but their *style* wasn't. When I hid a whole family of attacks during
training, it caught between 0% and 75% of that family. So treat detection as the safety net and the
access policy as the wall: an agent that was never given a way to send email can't be tricked into
sending one. [The benchmark](docs/benchmark.md) has the full results, and you can re-run it.

Scanning takes about a millisecond for a typical text. It happens on your machine, and no text
leaves it.

## Try it

**See the dashboard** (Python 3.11 or later):

```bash
git clone https://github.com/divtandon/The-Guardian
cd The-Guardian
pip install ./gateway ./app
GUARDIAN_DEMO=1 python -m uvicorn theguardian_app.main:app
```

Open <http://127.0.0.1:8000>. In PowerShell, run `$env:GUARDIAN_DEMO = "1"` first, then the last
line without its first word.

**Protect a real folder** with the official MCP filesystem server, which also needs Node.js:

```bash
guardian init my-gateway
cd my-gateway
guardian check                     # starts the servers and lists what each agent may use
guardian run --agent my-agent      # what your app launches instead of the server itself
```

[Connect Claude Code, Claude Desktop, Cursor or your own agent](examples/clients/README.md), or
[follow the filesystem example](examples/real-filesystem/README.md).

**Run the gateway and dashboard together** with Docker, or put the demo online:
[docs/deploy.md](docs/deploy.md).

## The policy

```yaml
agents:
  research-agent:
    allowed_servers:
      - name: files
        allowed_tools: [read_file, list_directory]
        allowed_paths: ["/shared/**"]
        max_calls_per_minute: 30
default_policy: deny
```

Edit the file or use the dashboard. Changes apply on the next call, without a restart.

![The dashboard overview: calls per hour, recently stopped calls, and activity for each agent.](docs/images/overview.png)

*The demo dashboard. Its agents are invented, the text they read comes from public datasets, and
the verdicts come from the real policy engine and scanner.*

## Where it stands

This is an early working prototype, built by one student. It has had no outside security audit, and
nobody runs it in production yet. It can't see anything that goes around it, it only reads text, and
it doesn't track where data came from. [The threat model](docs/threat-model.md) lists what it stops
and what it doesn't.

If you're putting agents to work, or you're responsible for keeping them in check, I'd like to hear
what you need: [open an issue](https://github.com/divtandon/The-Guardian/issues).

## Find your way around

| | |
|---|---|
| [gateway/](gateway/) | The gateway and the `guardian` command |
| [app/](app/) | The dashboard |
| [benchmarks/](benchmarks/) | Dataset list, training and evaluation |
| [examples/](examples/) | A real server to protect, and client setup |
| [demo/](demo/) | A staged attack, step by step: `./demo/run_demo.sh` |
| [docs/threat-model.md](docs/threat-model.md) | What it defends against, and what it doesn't |
| [docs/test-plan.md](docs/test-plan.md) | What's tested, and what isn't |
| [SECURITY.md](SECURITY.md) | Reporting a problem |
| [docs/background.md](docs/background.md) | Who built this, and why |

To work on it, install with `pip install -e "./gateway[dev]" -e "./app[dev]"` and run the checks in
the [test plan](docs/test-plan.md).
