"""GET /api/policies — view the current policy. PUT and DELETE /api/policies/{agent_id} —
change one agent's access. POST /api/policies/test — ask "would this call be allowed?"

The dashboard and the gateway share one policy.yaml and one set of validation rules
(theguardian.policy). The gateway notices an edit by itself on the next call, which is
what lets a change here take effect without restarting anything.
"""

from __future__ import annotations

import os
from pathlib import Path as FilePath
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, Field
from theguardian.models import AgentPolicy, PolicyConfig
from theguardian.policy import PolicyEngine, PolicyError, read_policy, write_policy

router = APIRouter(prefix="/api/policies", tags=["policies"])

AgentId = Annotated[str, Path(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")]

DEFAULT_POLICY_PATH = FilePath(
    os.environ.get(
        "GUARDIAN_POLICY_PATH",
        str(
            FilePath(__file__).parent.parent.parent.parent
            / "gateway"
            / "theguardian"
            / "config"
            / "policy.yaml"
        ),
    )
)


class PolicyQuestion(BaseModel):
    agent_id: str = Field(max_length=200)
    server: str = Field(max_length=200)
    tool: str = Field(max_length=200)
    params: dict[str, Any] = Field(default_factory=dict)


def _load() -> PolicyConfig:
    if not DEFAULT_POLICY_PATH.exists():
        return PolicyConfig()
    try:
        return read_policy(DEFAULT_POLICY_PATH)
    except PolicyError as error:
        # overwriting a file that can't be read would destroy whatever is in it
        raise HTTPException(409, f"The policy file needs fixing by hand first. {error}") from error


def _as_json(config: PolicyConfig) -> dict[str, Any]:
    return config.model_dump(exclude_none=True)


@router.get("")
def get_policies() -> dict[str, Any]:
    return _as_json(_load())


@router.put("/{agent_id}")
def put_policy(agent_id: AgentId, policy: AgentPolicy) -> dict[str, Any]:
    config = _load()
    config.agents[agent_id] = policy
    write_policy(DEFAULT_POLICY_PATH, config)
    return _as_json(config)


@router.delete("/{agent_id}")
def delete_policy(agent_id: AgentId) -> dict[str, Any]:
    config = _load()
    if config.agents.pop(agent_id, None) is None:
        raise HTTPException(404, f"There's no policy for '{agent_id}'.")
    write_policy(DEFAULT_POLICY_PATH, config)
    return _as_json(config)


@router.post("/test")
def would_allow(call: PolicyQuestion) -> dict[str, Any]:
    """Runs the gateway's own policy engine. Nothing is called, logged or counted."""
    if not DEFAULT_POLICY_PATH.exists():
        return {"allowed": False, "reason": "there is no policy yet, so every call is denied"}
    try:
        engine = PolicyEngine(DEFAULT_POLICY_PATH)
    except PolicyError as error:
        raise HTTPException(409, str(error)) from error
    return engine.is_allowed(call.agent_id, call.server, call.tool, call.params).model_dump()
