"""Pydantic models for policy configuration and policy decisions."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ServerPolicy(BaseModel):
    """Policy for a single downstream MCP server available to an agent."""

    name: str
    allowed_tools: list[str] = Field(default_factory=list)
    deny_tools: list[str] = Field(default_factory=list)
    allowed_paths: list[str] | None = None
    max_calls_per_minute: int | None = None


class AgentPolicy(BaseModel):
    """Policy for a single agent: which servers/tools it may call."""

    allowed_servers: list[ServerPolicy] = Field(default_factory=list)


class PolicyConfig(BaseModel):
    """Top-level policy configuration loaded from policy.yaml."""

    agents: dict[str, AgentPolicy] = Field(default_factory=dict)
    default_policy: Literal["allow", "deny"] = "deny"


class PolicyDecision(BaseModel):
    """Result of evaluating a tool call against policy."""

    allowed: bool
    reason: str


class Finding(BaseModel):
    """One piece of evidence: which rule matched, on what text, and how it was hidden."""

    category: str
    evidence: str
    found_in: str = "plain"


class ScanResult(BaseModel):
    """Result of scanning a tool response for likely prompt-injection content."""

    risk_score: float
    matched_patterns: list[str] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    action: Literal["pass", "flag", "block"]
