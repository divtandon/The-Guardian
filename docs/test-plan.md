# Test plan

What's actually tested, categorized the way a QA course would categorize it, not just "there are tests." 63 tests across `gateway/tests/` as of Phase 2.

## Categories

**Black-box (behavioral, no knowledge of internals) vs. white-box (exercises internal logic directly)**

| File | Black-box | White-box |
|---|---|---|
| `test_policy.py` | Allow/deny outcomes for given inputs | `reload()` picking up a changed file; rate-limiter's internal sliding window scoped correctly per (agent, server) |
| `test_scanner.py` | Every fixture payload/benign text gets the right verdict | The noisy-OR scoring formula itself — `test_two_medium_hits_combine_via_noisy_or` asserts the exact combined score, not just the resulting action |
| `test_audit.py` | Log-then-query roundtrip returns what was written | Redaction internals — filename preserved, directory hidden, hash deterministic |
| `test_smoke.py` | Full black-box: real MCP client/server round trip, only the observable result (blocked vs. allowed, and whether the mock server's call log is empty) is asserted |

**Functional vs. regression**

Everything above is functional testing (does the unit do what it's supposed to). There's no dedicated regression suite yet — at this project's size, the functional suite doubles as the regression suite: a future change to `policy.py` or `scanner.py` that breaks prior behavior fails one of these same tests. That stops being true once the test suite gets large enough that a real regression subset (a curated "these must never break" tier) becomes worth maintaining separately — not yet.

**Structural vs. model-based**

The parametrized tests over `INJECTION_PAYLOADS` / `BENIGN_TEXTS` are the closest thing here to model-based testing: the fixture set is a small model of "the space of injection attempts vs. normal tool output," and every entry in it is a test case, rather than hand-writing one test per code path through `scanner.py`.

## What's covered

- Policy engine: allow/deny for every rule type (tool allow-list, `deny_tools`, wildcard `allowed_paths`, rate limiting, unknown agent/server), hot reload.
- Scanner: all 6 rule categories, both individually and combined (noisy-OR), plus explicit false-positive guards (fixture texts chosen to share keywords with real rules without tripping them).
- Audit log: write/query roundtrip, filtering (agent, decision, min risk score), ordering, redaction (secrets, paths, embedded emails).
- End-to-end: a real MCP `Client`/`Server` round trip over an in-process transport proves policy enforcement actually blocks a call before the downstream mock server is ever invoked (not just that the function returns the right value in isolation).

## What isn't covered yet

- **Dashboard (Phase 3)**: `app/tests/test_api.py` covers the REST endpoints; the NiceGUI pages themselves don't have browser-level/e2e tests — manually verified per the plan's verification section instead.
- **Load / stress on rate limiting**: the rate limiter is tested for correctness at a handful of calls, not under concurrent load or clock edge cases (a call landing exactly at the 60-second boundary).
- **Scanner precision/recall against attacks not in the fixture set**: `scripts/llm_judge_eval.py` (Phase 4 stretch goal) measures this directly against an LLM judge, but it's a one-time comparison script, not part of the regular suite.
- **Docker image correctness**: covered by `docker-compose up` working (manual verification step), not an automated container test.
