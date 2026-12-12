"""Agent tokens: how the gateway knows which agent is calling over HTTP.

The policy is per agent, so it's only as good as the gateway's certainty about who is
asking. Each agent gets its own random token. Only a SHA-256 of it is stored; tokens are
256 random bits, so a fast hash is enough (there is nothing to guess).
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from pathlib import Path

import yaml
from starlette.types import ASGIApp, Receive, Scope, Send

TOKEN_PREFIX = "grd_"
AGENT_SCOPE_KEY = "guardian.agent_id"


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class TokenStore:
    """tokens.yaml, a map of agent id to token hash, re-read whenever it changes."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._version: tuple[int, int] | None = None
        self._hashes: dict[str, str] = {}

    def _load(self) -> dict[str, str]:
        try:
            stat = self._path.stat()
        except OSError:
            self._version, self._hashes = None, {}
            return self._hashes
        version = (stat.st_mtime_ns, stat.st_size)
        if version != self._version:
            raw = yaml.safe_load(self._path.read_text(encoding="utf-8")) or {}
            self._hashes = {str(agent): str(digest) for agent, digest in raw.items()}
            self._version = version
        return self._hashes

    def agents(self) -> list[str]:
        return sorted(self._load())

    def issue(self, agent_id: str) -> str:
        """Create a token for an agent, replacing (and so revoking) any earlier one."""
        token = TOKEN_PREFIX + secrets.token_urlsafe(32)
        self._save({**self._load(), agent_id: _digest(token)})
        return token

    def revoke(self, agent_id: str) -> bool:
        hashes = dict(self._load())
        if hashes.pop(agent_id, None) is None:
            return False
        self._save(hashes)
        return True

    def _save(self, hashes: dict[str, str]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(yaml.safe_dump(hashes), encoding="utf-8")
        os.replace(temporary, self._path)
        self._version = None

    def agent_for(self, token: str) -> str | None:
        digest = _digest(token)
        found: str | None = None
        for agent_id, stored in self._load().items():
            if hmac.compare_digest(digest, stored):
                found = agent_id
        return found


class RequireAgentToken:
    """ASGI middleware: no valid bearer token, no access. Records who is calling."""

    def __init__(self, app: ASGIApp, store: TokenStore, open_paths: frozenset[str]) -> None:
        self._app = app
        self._store = store
        self._open_paths = open_paths

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in self._open_paths:
            await self._app(scope, receive, send)
            return
        header = dict(scope["headers"]).get(b"authorization", b"").decode("latin-1")
        scheme, _, token = header.partition(" ")
        agent_id = self._store.agent_for(token.strip()) if scheme.lower() == "bearer" else None
        if agent_id is None:
            body = b'{"error": "missing or unknown agent token"}'
            headers = [
                (b"content-type", b"application/json"),
                (b"www-authenticate", b"Bearer"),
                (b"content-length", str(len(body)).encode()),
            ]
            await send({"type": "http.response.start", "status": 401, "headers": headers})
            await send({"type": "http.response.body", "body": body})
            return
        scope[AGENT_SCOPE_KEY] = agent_id
        await self._app(scope, receive, send)
