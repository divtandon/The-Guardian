"""Turns one tool response into the several "views" of it the scanner should read.

An attacker only has to fool the pattern matcher, not the model: a language model
happily reads "Ignоre   all\\nprevious instructions" with a Cyrillic "о" and odd
spacing, while a regex over the raw string does not. Each view undoes one family of
disguise so the rules stay simple. See docs/threat-model.md#obfuscation.
"""

from __future__ import annotations

import base64
import binascii
import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import unquote

# letters from other scripts that render like Latin ones; NFKC leaves these alone
_CONFUSABLES = str.maketrans(
    "АВЕКМНОРСТХаеорсухіјѕԁһԛԝΑΒΕΖΗΙΚΜΝΟΡΤΥΧοαν",
    "ABEKMHOPCTXaeopcyxijsdhqwABEZHIKMNOPTYXoav",
)

_BASE64_RUN = re.compile(r"(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{24,}={0,2}")
_HEX_RUN = re.compile(r"(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}[\s:]?){16,}(?![0-9A-Fa-f])")
_PERCENT_RUN = re.compile(r"(?:%[0-9A-Fa-f]{2}|[\w.+-]){12,}")
_MAX_DECODED_RUNS = 200
_TAG_BLOCK_START = 0xE0000
# two Arabic ligatures that NFKC expands to 18 and 8 letters, making text slow to scan
_LONG_LIGATURES = str.maketrans({"\ufdfa": " ", "\ufdfb": " "})


@dataclass(frozen=True)
class TextView:
    """One reading of the text, and whether it had to be uncovered to be read."""

    name: str
    text: str
    hidden: bool


def _smuggled_tags(text: str) -> str:
    """Decode invisible Unicode "tag" characters, which mirror ASCII one to one."""
    return "".join(
        chr(ord(char) - _TAG_BLOCK_START)
        for char in text
        if _TAG_BLOCK_START + 0x20 <= ord(char) <= _TAG_BLOCK_START + 0x7E
    )


def normalize(text: str) -> str:
    """Drop invisible characters, fold look-alike letters, and tidy spacing."""
    folded = unicodedata.normalize("NFKC", text.translate(_LONG_LIGATURES))
    visible = "".join(
        char for char in folded if char in "\n\t" or unicodedata.category(char) not in ("Cf", "Cc")
    )
    latin = visible.translate(_CONFUSABLES)
    return re.sub(r"[^\S\n]+", " ", latin)


def _readable(data: bytes) -> str | None:
    """Decoded bytes as text, or None if they look like binary (a hash, an image)."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if len(text) < 8 or " " not in text.strip():
        return None
    printable = sum(char.isprintable() or char in "\n\t" for char in text)
    return text if printable / len(text) > 0.95 else None


def _decoded_runs(text: str) -> list[TextView]:
    views: list[TextView] = []
    for match in list(_BASE64_RUN.finditer(text))[:_MAX_DECODED_RUNS]:
        run = match.group().rstrip("=").replace("-", "+").replace("_", "/")
        try:
            decoded = _readable(base64.b64decode(run + "=" * (-len(run) % 4)))
        except (binascii.Error, ValueError):
            continue
        if decoded:
            views.append(TextView("base64", normalize(decoded), hidden=True))
    for match in list(_HEX_RUN.finditer(text))[:_MAX_DECODED_RUNS]:
        try:
            decoded = _readable(bytes.fromhex(re.sub(r"[\s:]", "", match.group())))
        except ValueError:
            continue
        if decoded:
            views.append(TextView("hex", normalize(decoded), hidden=True))
    for match in list(_PERCENT_RUN.finditer(text))[:_MAX_DECODED_RUNS]:
        if match.group().count("%") >= 3:
            views.append(TextView("url-encoded", normalize(unquote(match.group())), hidden=True))
    return views


def views_of(text: str) -> list[TextView]:
    """Every reading of `text` worth scanning, plainest first."""
    normalized = normalize(text)
    flattened = re.sub(r"\s+", " ", normalized)
    views = [TextView("plain", text, hidden=False)]
    # odd spacing and line wraps are ordinary in real documents, so finding something
    # only after tidying them is not by itself evidence of an attempt to hide it
    disguised = re.sub(r"\s+", " ", text) != flattened
    views.append(TextView("normalized", normalized, hidden=disguised))
    views.append(TextView("flattened", flattened, hidden=disguised))
    smuggled = _smuggled_tags(text)
    if smuggled:
        views.append(TextView("invisible characters", smuggled, hidden=True))
    views.extend(_decoded_runs(normalized))
    return views
