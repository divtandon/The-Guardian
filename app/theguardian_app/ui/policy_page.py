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
from theguardian_app.ui.theme import (
    BORDER,
    SURFACE_1,
    TEXT_MUTED,
    TEXT_PRIMARY,
    apply_theme,
    explainer,
    page_header,
)


def _parse_csv(value: str | None) -> list[str]:
    return [item.strip() for item in (value or "").split(",") if item.strip()]


@ui.page("/policies")
def policy_page() -> None:
    apply_theme()
    page_header("/policies")

    with ui.column().classes("max-w-4xl mx-auto px-6 py-8 gap-4 w-full"):
        ui.label("Policy").classes("text-2xl font-bold").style(f"color: {TEXT_PRIMARY};")
        ui.label("Deny-by-default: an agent/tool pair not listed here is blocked.").style(
            f"color: {TEXT_MUTED};"
        )

        explainer(
            "What is a 'policy', and why does it matter?",
            "A policy is a permission list — like a guest list at a locked door. It spells "
            "out exactly which AI agent is allowed to use which tool, and under what "
            "conditions (for example, 'this agent may only read files inside this one "
            "folder'). If a request isn't explicitly on the list, The Guardian blocks it "
            "automatically — that's called 'deny-by-default,' and it's the safest way to "
            "run software you can't fully supervise. The form below lets you grant a new "
            "permission without editing any config files by hand.",
        )

        with (
            ui.card()
            .classes("w-full mt-2")
            .style(f"background: {SURFACE_1}; border: 1px solid {BORDER}; box-shadow: none;")
        ):
            ui.label("Current policy.yaml").classes("text-sm font-semibold").style(
                f"color: {TEXT_PRIMARY};"
            )
            current_view = ui.code("").classes("w-full")

        def refresh_current() -> None:
            current_view.content = json.dumps(load_policy_file(), indent=2)

        refresh_current()

        with (
            ui.card()
            .classes("w-full")
            .style(f"background: {SURFACE_1}; border: 1px solid {BORDER}; box-shadow: none;")
        ):
            ui.label("Add or update a server policy").classes("text-sm font-semibold mb-2").style(
                f"color: {TEXT_PRIMARY};"
            )
            with ui.grid(columns=2).classes("gap-2 w-full"):
                agent_input = ui.input("Agent ID").props(
                    'outlined dense hint="A name for the AI agent this rule applies to, '
                    'e.g. \'research-agent\'"'
                )
                server_input = ui.input("Server name").props(
                    'outlined dense hint="Which tool provider this covers, '
                    'e.g. \'filesystem\' or \'web-search\'"'
                )
                allowed_tools_input = ui.input("Allowed tools (comma-separated)").props(
                    'outlined dense hint="Specific actions this agent may take, '
                    'e.g. read_file, search"'
                )
                deny_tools_input = ui.input("Denied tools (comma-separated)").props(
                    'outlined dense hint="Actions explicitly forbidden even if otherwise '
                    'allowed, e.g. delete_file"'
                )
                allowed_paths_input = ui.input("Allowed paths (comma-separated globs)").props(
                    'outlined dense hint="Restrict file access to specific folders, '
                    'e.g. /data/public/**"'
                )
                rate_limit_input = ui.number("Max calls/minute", format="%d").props(
                    'outlined dense hint="Optional speed limit to prevent runaway usage"'
                )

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
                ui.notify(
                    f"Saved policy for agent '{agent_id}', server '{server_name}'",
                    type="positive",
                )

            ui.button("Save", on_click=save).classes("mt-4").props("color=primary")
