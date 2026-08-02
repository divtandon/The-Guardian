"""Policy engine: evaluates tool calls against policy.yaml. Deny-by-default."""

from __future__ import annotations

import os
import time
from collections import defaultdict
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

import yaml

from theguardian.models import PolicyConfig, PolicyDecision

DEFAULT_POLICY_PATH = Path(
    os.environ.get("GUARDIAN_POLICY_PATH", str(Path(__file__).parent / "config" / "policy.yaml"))
)


class PolicyEngine:
    """Loads policy.yaml and evaluates agent/server/tool calls against it.

    Checks the file's mtime on every call and reloads automatically when it
    changes, so an edit made through the dashboard (a separate process, possibly
    a separate container) takes effect without restarting the gateway.
    """

    def __init__(self, policy_path: str | Path = DEFAULT_POLICY_PATH) -> None:
        self._path = Path(policy_path)
        self._config = self._load()
        self._mtime = self._path.stat().st_mtime
        self._call_history: dict[tuple[str, str], list[float]] = defaultdict(list)

    def reload(self) -> None:
        """Re-read policy.yaml from disk, picking up edits without a restart."""
        self._config = self._load()
        self._mtime = self._path.stat().st_mtime

    def _maybe_reload(self) -> None:
        try:
            current_mtime = self._path.stat().st_mtime
        except OSError:
            return
        if current_mtime != self._mtime:
            self.reload()

    def _load(self) -> PolicyConfig:
        raw = yaml.safe_load(self._path.read_text()) or {}
        return PolicyConfig.model_validate(raw)

    def is_allowed(
        self,
        agent_id: str,
        server: str,
        tool: str,
        params: dict[str, Any] | None = None,
    ) -> PolicyDecision:
        self._maybe_reload()
        params = params or {}

        agent_policy = self._config.agents.get(agent_id)
        if agent_policy is None:
            return PolicyDecision(
                allowed=False,
                reason=f"agent '{agent_id}' has no policy entry (default: {self._config.default_policy})",
            )

        server_policy = next(
            (s for s in agent_policy.allowed_servers if s.name == server), None
        )
        if server_policy is None:
            return PolicyDecision(
                allowed=False, reason=f"server '{server}' not allowed for agent '{agent_id}'"
            )

        if tool in server_policy.deny_tools:
            return PolicyDecision(
                allowed=False, reason=f"tool '{tool}' explicitly denied on server '{server}'"
            )

        if server_policy.allowed_tools and tool not in server_policy.allowed_tools:
            return PolicyDecision(
                allowed=False, reason=f"tool '{tool}' not in allow-list for server '{server}'"
            )

        # allowed_paths narrows path-taking tools (e.g. read_file); it has nothing
        # to say about a call with no 'path' argument (e.g. fetch_document takes a
        # document_id) — that's still governed by allowed_tools/deny_tools above.
        if server_policy.allowed_paths is not None:
            path = params.get("path")
            if isinstance(path, str) and not any(
                fnmatch(path, pattern) for pattern in server_policy.allowed_paths
            ):
                return PolicyDecision(
                    allowed=False,
                    reason=f"path '{path}' is outside allowed_paths for server '{server}'",
                )

        if server_policy.max_calls_per_minute is not None and not self._check_rate_limit(
            agent_id, server, server_policy.max_calls_per_minute
        ):
            return PolicyDecision(
                allowed=False,
                reason=(
                    f"rate limit exceeded "
                    f"({server_policy.max_calls_per_minute}/min) for server '{server}'"
                ),
            )

        return PolicyDecision(allowed=True, reason="allowed")

    def _check_rate_limit(self, agent_id: str, server: str, limit: int) -> bool:
        now = time.monotonic()
        key = (agent_id, server)
        history = self._call_history[key]
        cutoff = now - 60
        while history and history[0] < cutoff:
            history.pop(0)
        if len(history) >= limit:
            return False
        history.append(now)
        return True
