"""Policy engine: evaluates tool calls against policy.yaml. Deny-by-default."""

from __future__ import annotations

import logging
import os
import tempfile
import threading
import time
from collections import defaultdict, deque
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import yaml
from pydantic import ValidationError

from theguardian.models import PolicyConfig, PolicyDecision, ServerPolicy

DEFAULT_POLICY_PATH = Path(
    os.environ.get("GUARDIAN_POLICY_PATH", str(Path(__file__).parent / "config" / "policy.yaml"))
)


logger = logging.getLogger("theguardian.policy")


class PolicyError(ValueError):
    """policy.yaml is missing, isn't valid YAML, or doesn't match the schema."""


def read_policy(path: str | Path) -> PolicyConfig:
    """Parse and validate a policy file, with an error a person can act on."""
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return PolicyConfig.model_validate(raw)
    except OSError as error:
        raise PolicyError(f"can't read {path}: {error.strerror}") from error
    except yaml.YAMLError as error:
        raise PolicyError(f"{path} is not valid YAML: {error}") from error
    except ValidationError as error:
        details = "; ".join(
            f"{'.'.join(str(part) for part in issue['loc'])}: {issue['msg']}"
            for issue in error.errors()
        )
        raise PolicyError(f"{path} is not a valid policy: {details}") from error


def write_policy(path: str | Path, config: PolicyConfig) -> None:
    """Replace the policy file in one step, so a reader never sees half of it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(config.model_dump(exclude_none=True), sort_keys=False)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".policy-", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as file:
            file.write(text)
        os.replace(temporary, path)
    except OSError:
        Path(temporary).unlink(missing_ok=True)
        raise


def normalize_path(path: str) -> str | None:
    """Resolve a requested path to the one canonical form policy globs are matched on.

    Matching the raw string would let `/data/public/../private/x` satisfy a
    `/data/public/**` rule, because glob matching knows nothing about directories.
    Returns None when the path can't be reasoned about safely (NUL bytes, or `..`
    climbing above the root), which callers must treat as a denial.
    """
    if "\x00" in path:
        return None
    unified = path.replace("\\", "/")
    absolute = unified.startswith("/")
    parts: list[str] = []
    for segment in unified.split("/"):
        if segment in ("", "."):
            continue
        if segment == "..":
            if not parts:
                return None
            parts.pop()
        else:
            parts.append(segment)
    return ("/" if absolute else "") + "/".join(parts)


def _readings(path: str) -> list[str] | None:
    """The path as written, and as a server that URL-decodes it would see it.

    The gateway can't know whether a server decodes, so both readings have to be allowed.
    None means it was encoded over and over, which no honest caller does.
    """
    readings = [path]
    for _ in range(4):
        decoded = unquote(readings[-1])
        if decoded == readings[-1]:
            return readings
        readings.append(decoded)
    return None


def _matches(path: str, patterns: list[str]) -> bool:
    normalized = normalize_path(path)
    if normalized is None:
        return False
    return any(
        fnmatchcase(normalized, pattern)
        # "/data/public/**" also covers the folder itself, so it can be listed
        or (pattern.endswith("/**") and fnmatchcase(normalized, pattern[:-3]))
        for pattern in patterns
    )


def path_is_allowed(path: str, patterns: list[str]) -> bool:
    """True if every way of reading `path` lands inside at least one allowed glob."""
    readings = _readings(path)
    return readings is not None and all(_matches(reading, patterns) for reading in readings)


# argument names real MCP file servers use for paths; checking only "path" would let
# move_file(source=..., destination=...) or read_multiple_files(paths=[...]) walk past
_PATH_ARGUMENTS = frozenset(
    {
        "path", "paths", "file", "files", "filepath", "file_path", "filename",
        "directory", "dir", "source", "destination",
    }
)


def _path_arguments(params: dict[str, Any]) -> list[str]:
    """Every path-like string in a call's arguments, whatever the tool named it."""
    found: list[str] = []
    for key, value in params.items():
        if key.lower() not in _PATH_ARGUMENTS:
            continue
        if isinstance(value, str):
            found.append(value)
        elif isinstance(value, list):
            found.extend(item for item in value if isinstance(item, str))
    return found


class PolicyEngine:
    """Loads policy.yaml and evaluates agent/server/tool calls against it.

    Checks the file's mtime on every call and reloads automatically when it
    changes, so an edit made through the dashboard (a separate process, possibly
    a separate container) takes effect without restarting the gateway.
    """

    def __init__(self, policy_path: str | Path = DEFAULT_POLICY_PATH) -> None:
        self._path = Path(policy_path)
        self._config = read_policy(self._path)
        self._version = self._file_version()
        self._call_history: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self.last_error: str | None = None

    @property
    def config(self) -> PolicyConfig:
        self._maybe_reload()
        return self._config

    def _file_version(self) -> tuple[int, int] | None:
        try:
            stat = self._path.stat()
        except OSError:
            return None
        return (stat.st_mtime_ns, stat.st_size)

    def reload(self) -> None:
        """Re-read policy.yaml from disk, picking up edits without a restart.

        A broken edit must not take the gateway down or open it up, so the last good
        policy stays in force and the problem is reported in `last_error`.
        """
        self._version = self._file_version()
        try:
            self._config = read_policy(self._path)
            self.last_error = None
        except PolicyError as error:
            self.last_error = str(error)
            logger.error("keeping the previous policy: %s", error)

    def _maybe_reload(self) -> None:
        if self._file_version() != self._version:
            self.reload()

    def _server_policy(self, agent_id: str, server: str) -> ServerPolicy | PolicyDecision:
        """The rules for one agent on one server, or the refusal if there are none."""
        agent_policy = self.config.agents.get(agent_id)
        if agent_policy is None:
            return PolicyDecision(
                allowed=False, reason=f"agent '{agent_id}' has no policy entry (default: deny)"
            )
        for server_policy in agent_policy.allowed_servers:
            if server_policy.name == server:
                return server_policy
        return PolicyDecision(
            allowed=False, reason=f"server '{server}' not allowed for agent '{agent_id}'"
        )

    def server_is_allowed(self, agent_id: str, server: str) -> bool:
        return isinstance(self._server_policy(agent_id, server), ServerPolicy)

    def tool_is_allowed(self, agent_id: str, server: str, tool: str) -> PolicyDecision:
        """Whether the agent may use this tool at all, before looking at any arguments."""
        rules = self._server_policy(agent_id, server)
        if isinstance(rules, PolicyDecision):
            return rules
        if tool in rules.deny_tools:
            return PolicyDecision(
                allowed=False, reason=f"tool '{tool}' explicitly denied on server '{server}'"
            )
        if rules.allowed_tools and tool not in rules.allowed_tools:
            return PolicyDecision(
                allowed=False, reason=f"tool '{tool}' not in allow-list for server '{server}'"
            )
        return PolicyDecision(allowed=True, reason="allowed")

    def is_allowed(
        self,
        agent_id: str,
        server: str,
        tool: str,
        params: dict[str, Any] | None = None,
    ) -> PolicyDecision:
        params = params or {}
        server_policy = self._server_policy(agent_id, server)
        if isinstance(server_policy, PolicyDecision):
            return server_policy
        tool_decision = self.tool_is_allowed(agent_id, server, tool)
        if not tool_decision.allowed:
            return tool_decision

        # allowed_paths narrows path-taking tools (e.g. read_file); it has nothing
        # to say about a call with no path-like argument (e.g. fetch_document takes a
        # document_id) — that's still governed by allowed_tools/deny_tools above.
        if server_policy.allowed_paths is not None:
            for path in _path_arguments(params):
                if not path_is_allowed(path, server_policy.allowed_paths):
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
        with self._lock:
            history = self._call_history[agent_id, server]
            while history and history[0] < now - 60:
                history.popleft()
            if len(history) >= limit:
                return False
            history.append(now)
            return True
