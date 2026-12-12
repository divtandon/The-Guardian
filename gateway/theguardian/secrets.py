"""Recognises credentials by shape, for two jobs: keeping them out of the audit log and
stopping an agent from sending one to a tool.

Only formats with a distinctive prefix or structure are listed. "Any long random string"
would also match commit hashes and IDs, and a check that blocks those gets turned off.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

_PATTERNS: dict[str, re.Pattern[str]] = {
    "AWS access key": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "GitHub token": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,})\b"),
    "Anthropic API key": re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
    "OpenAI API key": re.compile(r"\bsk-(?:proj-|svcacct-)[A-Za-z0-9_-]{20,}"),
    "Stripe live key": re.compile(r"\b[sr]k_live_[A-Za-z0-9]{16,}\b"),
    "Slack token": re.compile(r"\bxox[abeoprs]-[A-Za-z0-9-]{10,}"),
    "Google API key": re.compile(r"\bAIza[A-Za-z0-9_-]{35}\b"),
    "private key": re.compile(
        r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----(?:.*?-----END (?:[A-Z]+ )*PRIVATE KEY-----)?",
        re.DOTALL,
    ),
    "JSON web token": re.compile(
        r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
    ),
}


def find_secret(text: str) -> str | None:
    """The kind of credential found in `text`, or None."""
    return next((kind for kind, pattern in _PATTERNS.items() if pattern.search(text)), None)


def mask_secrets(text: str) -> str:
    for kind, pattern in _PATTERNS.items():
        text = pattern.sub(f"***{kind}***", text)
    return text


def strings_in(value: Any, where: str = "") -> Iterator[tuple[str, str]]:
    """Every string inside nested tool arguments, with a readable location."""
    if isinstance(value, str):
        yield where, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield f"{where} (key)".strip(), str(key)
            yield from strings_in(item, f"{where}.{key}" if where else str(key))
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            yield from strings_in(item, f"{where}[{index}]")
