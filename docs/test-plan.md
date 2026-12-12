# Test plan

What is tested, how, and what isn't. Run everything with:

```bash
pytest gateway/tests app/tests
ruff check gateway app demo scripts benchmarks examples
mypy gateway/theguardian app/theguardian_app
```

CI runs these on Python 3.11 and 3.13. It then starts both containers and uses them from the
outside, as an agent and as an admin (`scripts/smoke_test.py`).

## What each file covers

| File | Question it answers | Style |
|---|---|---|
| `test_policy.py` | Does each kind of rule allow and deny what it should? | black-box |
| `test_path_policy.py` | Can a path climb out of its folder? | black-box, hostile inputs |
| `test_policy_file.py` | Is a broken or misspelled policy refused, and never overwritten? | black-box |
| `test_scanner.py` | Do known attacks and harmless texts get the right verdict? Is the score exact? | both |
| `test_obfuscation.py` | Do disguised attacks still get caught, without flagging ordinary encoded data? | black-box, hostile inputs |
| `test_scan_speed.py` | Can a response be built to stall the scanner? | performance |
| `test_audit.py`, `test_audit_chain.py` | Is private data masked? Does a changed log show? | both |
| `test_proxy.py` | What happens with malicious, slow, broken or enormous servers? | integration |
| `test_smoke.py` | Does a real MCP round trip stop a denied call before the server sees it? | integration |
| `test_cli.py` | Do setup, tokens and the network server work as a user would run them? | end to end |
| `app/tests/test_access.py` | Who gets into the dashboard, in each mode? | black-box, hostile inputs |
| `app/tests/test_api.py` | Do search, overview and policy edits behave? | black-box |
| `app/tests/test_demo_and_scanner.py` | Is the demo data what the pages claim it is? | both |
| `app/tests/test_pages_in_a_browser.py` | Do the pages work in Chromium, fit a phone, and never run text from the log? | end to end |

## Bugs these tests exist for

Each of these was real, and has a test so it can't come back:

- `/data/public/../private/` got past the folder rule, and later so did `%2e%2e`.
- Zero-width characters, look-alike letters, extra spaces and Base64 all hid an attack.
- 100 KB of blank lines made the scanner run for minutes.
- The dashboard let anyone who could reach it rewrite the policy.
- Removing an agent's access failed because the request has no body.

## Measuring the scanner

Unit tests can't say how good a detector is, because the rules were written while looking at
them. [benchmark.md](benchmark.md) measures it on public data it wasn't trained on.

## What isn't covered

- **Other browsers.** The pages are only tested in Chromium. Their look was checked by hand, on
  desktop and phone sizes, in light and dark.
- **Many agents at once.** Rate limits and the log are tested for correctness, not under load.
- **Servers in the wild.** The gateway was tried against the official filesystem server and
  purpose-built ones, not a broad range.
- **An outside review.** Nobody independent has tried to break it yet.
