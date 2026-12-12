# Security

The Guardian is an early prototype. It has not had an outside security audit.

## Reporting a problem

If GitHub shows a **Report a vulnerability** button on this repository's Security tab, please use
it: the report stays private. Otherwise, open an issue that says you found a security problem,
without the details, and I'll arrange a private way to talk.

It helps to include the version or commit, what you sent, what happened, and what you expected.

## What counts

- A call the policy should deny that goes through
- One agent acting as another, or access without a token or password
- A change to the audit log that `guardian verify` doesn't notice, beyond the limits listed in
  the [threat model](docs/threat-model.md#what-it-doesnt-stop)
- Text in a tool response or the log that runs code in the gateway or the dashboard
- Input that makes the gateway hang or crash

An attack phrase the scanner misses is expected and not a vulnerability by itself. Those are still
welcome as ordinary issues, because each one makes the test data better.
