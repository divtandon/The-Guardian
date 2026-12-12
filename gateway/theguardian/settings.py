"""guardian.yaml: which real MCP servers sit behind the gateway, and how to reach them."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Annotated

import yaml
from mcp.client.client import Client
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

# no underscores: "<server>__<tool>" has to split back apart without guessing
ServerName = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9-]{0,40}$")]
_VARIABLE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


class ConfigError(ValueError):
    """guardian.yaml has a problem; the message says what and where."""


def _fill_variables(value: str) -> str:
    """Replace ${NAME} from the environment, so credentials never live in the file."""

    def lookup(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in os.environ:
            raise ConfigError(f"environment variable {name} is not set")
        return os.environ[name]

    return _VARIABLE.sub(lookup, value)


class StdioServer(BaseModel):
    """A server the gateway starts itself and talks to over stdin/stdout."""

    model_config = ConfigDict(extra="forbid")

    command: str
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    cwd: str | None = None

    def connect(self) -> Client:
        return Client(
            stdio_client(
                StdioServerParameters(
                    command=self.command,
                    args=[_fill_variables(arg) for arg in self.args],
                    env={key: _fill_variables(value) for key, value in self.env.items()} or None,
                    cwd=self.cwd,
                )
            )
        )


class HttpServer(BaseModel):
    """A server that is already running somewhere, reached over streamable HTTP."""

    model_config = ConfigDict(extra="forbid")

    url: str = Field(pattern=r"^https?://")
    headers: dict[str, str] = Field(default_factory=dict)

    def connect(self) -> Client:
        headers = {key: _fill_variables(value) for key, value in self.headers.items()}
        return Client(
            streamable_http_client(self.url, http_client=create_mcp_http_client(headers=headers))
        )


class Settings(BaseModel):
    """Everything in guardian.yaml. Relative paths are relative to that file."""

    model_config = ConfigDict(extra="forbid")

    servers: dict[ServerName, StdioServer | HttpServer] = Field(min_length=1)
    policy: str = "policy.yaml"
    tokens: str = "tokens.yaml"
    audit_log: str = "data/audit.db"
    timeout_seconds: float = Field(default=60, gt=0)

    def connect(self) -> dict[str, Client]:
        return {name: server.connect() for name, server in self.servers.items()}


def load_settings(path: str | Path) -> Settings:
    path = Path(path).resolve()
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        settings = Settings.model_validate(raw)
    except OSError as error:
        raise ConfigError(f"can't read {path}: {error.strerror}") from error
    except yaml.YAMLError as error:
        raise ConfigError(f"{path} is not valid YAML: {error}") from error
    except ValidationError as error:
        details = "; ".join(
            f"{'.'.join(str(part) for part in issue['loc'])}: {issue['msg']}"
            for issue in error.errors()
        )
        raise ConfigError(f"{path}: {details}") from error

    def resolve(value: str) -> str:
        return str(path.parent / value)

    # environment variables win, so one image can run with different storage
    return settings.model_copy(
        update={
            "policy": os.environ.get("GUARDIAN_POLICY_PATH") or resolve(settings.policy),
            "tokens": os.environ.get("GUARDIAN_TOKENS_PATH") or resolve(settings.tokens),
            "audit_log": os.environ.get("GUARDIAN_DB_PATH") or resolve(settings.audit_log),
        }
    )
