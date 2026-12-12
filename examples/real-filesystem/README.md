# Protect a real MCP server in two minutes

This puts The Guardian in front of the [official MCP filesystem server](https://github.com/modelcontextprotocol/servers/tree/main/src/filesystem). You need Python 3.11+ and Node.js (for `npx`).

```bash
pip install -e ./gateway
python examples/real-filesystem/try_it.py
```

The script creates a temporary folder with four files, starts the real server behind the gateway, and then acts as an agent:

| The agent tries to | What happens |
|---|---|
| list the tools | sees 3 of the server's tools; the write and delete tools aren't shown |
| read `notes.txt` | gets the file |
| read `vendor-notes.md`, which has an instruction planted in it | the response is blocked |
| read `private/customers.csv` directly | denied by the access policy |
| reach it with `shared/../private/customers.csv` | denied: paths are resolved before they're checked |
| write a file | denied: the tool was never granted |

Finally it checks that the audit log is intact.

## Use it with your own folder

```bash
guardian init my-gateway                 # writes guardian.yaml and policy.yaml
guardian check -c my-gateway/guardian.yaml
```
