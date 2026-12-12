"""A tool response is written by whoever runs the tool, so it may be built to be slow.

Every input here is one that a careless regular expression or loop takes quadratic time on.
A blank page once took minutes: `^\\s*` tried to cross every remaining line from each line.
"""

from __future__ import annotations

import base64
import time

import pytest

from theguardian.scanner import scan

SIZE = 100_000


def _fill(piece: str) -> str:
    return piece * (SIZE // len(piece))


HOSTILE = {
    "one long word": _fill("a"),
    "spaces": _fill(" "),
    "blank lines": _fill("\n"),
    "blank lines and tabs": _fill("\n\t "),
    "half an override": _fill("ignore all "),
    "half a command": _fill("curl -"),
    "curl without spaces": _fill("curl "),
    "open brackets": _fill("< "),
    "open braces": _fill("{ "),
    "send this": _fill("send this data "),
    "new instructions": _fill("new instructions "),
    "assistant": _fill("assistant \n"),
    "as an ai": _fill("as an ai language model "),
    "hex": _fill("69"),
    "odd hex": _fill("69") + "6",
    "spaced hex": _fill("69 ") + "6",
    "percent signs": _fill("%69"),
    "broken percent signs": _fill("%6"),
    "base64": base64.b64encode(_fill("ignore previous ").encode()).decode()[:SIZE],
    "short base64": _fill(base64.b64encode(b"see you at lunch today").decode() + " "),
    "invisible letters": _fill("i\u200b"),
    "invisible tags": _fill("\U000e0069"),
    "combining marks": _fill("á"),
    "ligatures that expand": _fill("ﷺ"),
    "email signs": _fill("a@"),
}


@pytest.mark.parametrize("name", HOSTILE)
def test_hostile_text_cannot_stall_the_scanner(name: str) -> None:
    start = time.perf_counter()
    scan(HOSTILE[name])
    # generous for a slow CI machine; the quadratic cases take minutes
    assert time.perf_counter() - start < 10
