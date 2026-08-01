"""Policy editor: view the current policy.yaml and add/update one agent's server
policy through a form. Writes go through the same file the gateway auto-reloads
from (`gateway/theguardian/policy.py` checks the file's mtime on every call) —
no restart needed for an edit here to take effect.
"""

from __future__ import annotations

import json

from nicegui import ui

from theguardian_app.routers.policies import (
    AgentPolicyIn,
    ServerPolicyIn,
    load_policy_file,
    save_policy_file,
)


def _parse_csv(value: str | None) -> list[str]:
    return [item.strip() for item in (value or "").split(",") if item.strip()]


@ui.page("/policies")
def policy_page() -> None:
    ui.label("Policy").classes("text-2xl font-bold")
    ui.label("Deny-by-default: an agent/tool pair not listed here is blocked.").classes(
        "text-gray-500"
    )

    current_view = ui.code("").classes("w-full")

    def refresh_current() -> None:
        current_view.content = json.dumps(load_policy_file(), indent=2)

    refresh_current()

    ui.label("Add or update a server policy").classes("text-lg font-semibold mt-6")
    with ui.grid(columns=2).classes("gap-2 max-w-2xl"):
        agent_input = ui.input("Agent ID").props("outlined dense")
        server_input = ui.input("Server name").props("outlined dense")
        allowed_tools_input = ui.input("Allowed tools (comma-separated)").props("outlined dense")
        deny_tools_input = ui.input("Denied tools (comma-separated)").props("outlined dense")
        allowed_paths_input = ui.input("Allowed paths (comma-separated globs)").props(
            "outlined dense"
        )
        rate_limit_input = ui.number("Max calls/minute", format="%d").props("outlined dense")

    def save() -> None:
        agent_id = (agent_input.value or "").strip()
        server_name = (server_input.value or "").strip()
        if not agent_id or not server_name:
            ui.notify("Agent ID and server name are both required", type="warning")
            return

        data = load_policy_file()
        agents = data.setdefault("agents", {})
        existing = agents.get(agent_id, {"allowed_servers": []})
        other_servers = [
            ServerPolicyIn(**s)
            for s in existing.get("allowed_servers", [])
            if s.get("name") != server_name
        ]

        new_server = ServerPolicyIn(
            name=server_name,
            allowed_tools=_parse_csv(allowed_tools_input.value),
            deny_tools=_parse_csv(deny_tools_input.value),
            allowed_paths=_parse_csv(allowed_paths_input.value) or None,
            max_calls_per_minute=(
                int(rate_limit_input.value) if rate_limit_input.value is not None else None
            ),
        )

        agents[agent_id] = AgentPolicyIn(
            allowed_servers=[*other_servers, new_server]
        ).model_dump(exclude_none=True)
        save_policy_file(data)
        refresh_current()
        ui.notify(f"Saved policy for agent '{agent_id}', server '{server_name}'", type="positive")

    ui.button("Save", on_click=save).classes("mt-4").props("color=primary")
