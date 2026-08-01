"""GET /api/policies — view the current policy. PUT /api/policies/{agent_id} —
update one agent's policy.

This intentionally reads/writes the same policy.yaml file the gateway reads,
rather than calling the gateway over the network — the two services are meant to
be independently deployable (see docker-compose.yml), so `app` doesn't depend on
`gateway`'s package. The gateway picks up the edit on its own: `PolicyEngine`
checks the file's mtime on every call and reloads automatically
(gateway/theguardian/policy.py) — that's what satisfies spec §13's "policy edits
take effect without restarting the gateway."
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/policies", tags=["policies"])

DEFAULT_POLICY_PATH = Path(
    os.environ.get(
        "GUARDIAN_POLICY_PATH",
        str(
            Path(__file__).parent.parent.parent.parent
            / "gateway"
            / "theguardian"
            / "config"
            / "policy.yaml"
        ),
    )
)

_EMPTY_POLICY: dict[str, Any] = {"agents": {}, "default_policy": "deny"}


class ServerPolicyIn(BaseModel):
    name: str
    allowed_tools: list[str] = Field(default_factory=list)
    deny_tools: list[str] = Field(default_factory=list)
    allowed_paths: list[str] | None = None
    max_calls_per_minute: int | None = None


class AgentPolicyIn(BaseModel):
    allowed_servers: list[ServerPolicyIn] = Field(default_factory=list)


def _load() -> dict[str, Any]:
    if not DEFAULT_POLICY_PATH.exists():
        return dict(_EMPTY_POLICY)
    return yaml.safe_load(DEFAULT_POLICY_PATH.read_text()) or dict(_EMPTY_POLICY)


def _save(data: dict[str, Any]) -> None:
    DEFAULT_POLICY_PATH.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_POLICY_PATH.write_text(yaml.safe_dump(data, sort_keys=False))


@router.get("")
def get_policies() -> dict[str, Any]:
    return _load()


@router.put("/{agent_id}")
def put_policy(agent_id: str, policy: AgentPolicyIn) -> dict[str, Any]:
    data = _load()
    data.setdefault("agents", {})[agent_id] = policy.model_dump(exclude_none=True)
    _save(data)
    return data
