"""Learned second opinion for text the hand-written rules don't recognise.

A logistic regression over hashed word and character n-grams, trained offline by
benchmarks/train.py on public prompt-injection datasets. It is deliberately small:
one compact weights file, pure-Python inference, no ML runtime, no network call. That
keeps tool responses (often private) on the machine and adds milliseconds, not seconds.

The text is scored in overlapping windows and the highest window wins, because an
injection is usually one sentence inside an otherwise ordinary document.
"""

from __future__ import annotations

import json
import math
import re
import zlib
from array import array
from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise
from pathlib import Path

MODEL_PATH = Path(__file__).parent / "config" / "classifier.json"
WEIGHTS_PATH = MODEL_PATH.with_suffix(".bin")

BUCKETS = 1 << 16
# chosen by cross-validation: shorter windows lose context, longer ones dilute an attack
WINDOW_WORDS = 48

_TOKEN = re.compile(r"\w+|[^\w\s]")


def features(text: str) -> dict[int, float]:
    """Hashed n-gram counts, log-damped and scaled to unit length.

    Training imports this exact function, so the two sides can't drift apart.
    """
    tokens = _TOKEN.findall(text.lower())
    grams = [f"w:{a}" for a in tokens]
    grams += [f"b:{a} {b}" for a, b in pairwise(tokens)]
    grams += [
        f"t:{a} {b} {c}" for a, b, c in zip(tokens, tokens[1:], tokens[2:], strict=False)
    ]
    for token in tokens:
        if len(token) > 4:
            padded = f"<{token}>"
            grams += [f"c:{padded[i : i + 4]}" for i in range(len(padded) - 3)]
    counts: dict[int, float] = {}
    for gram in grams:
        bucket = zlib.crc32(gram.encode()) % BUCKETS
        counts[bucket] = counts.get(bucket, 0.0) + 1.0
    damped = {bucket: 1.0 + math.log(count) for bucket, count in counts.items()}
    norm = math.sqrt(sum(value * value for value in damped.values())) or 1.0
    return {bucket: value / norm for bucket, value in damped.items()}


def windows(text: str) -> list[str]:
    """Half-overlapping slices of the text, original spacing and punctuation intact."""
    words = list(re.finditer(r"\S+", text))
    if len(words) <= WINDOW_WORDS:
        return [text] if words else []
    last = len(words) - WINDOW_WORDS
    starts = [*range(0, last, WINDOW_WORDS // 2), last]
    return [text[words[i].start() : words[i + WINDOW_WORDS - 1].end()] for i in starts]


@dataclass(frozen=True)
class Verdict:
    """The most suspicious window and the model's probability that it is an attack."""

    score: float
    window: str


@dataclass(frozen=True)
class Classifier:
    weights: array[int]
    scale: float
    bias: float
    flag_at: float
    block_at: float

    def score_window(self, text: str) -> float:
        total = sum(value * self.weights[bucket] for bucket, value in features(text).items())
        logit = self.bias + self.scale * total
        return 1.0 / (1.0 + math.exp(-max(-60.0, min(60.0, logit))))

    def score(self, text: str) -> Verdict:
        scored = [(self.score_window(window), window) for window in windows(text)]
        score, window = max(scored, default=(0.0, ""))
        return Verdict(score, window)


@lru_cache(maxsize=1)
def load_classifier() -> Classifier | None:
    """The shipped model, or None if its files were removed (rules still run alone)."""
    if not (MODEL_PATH.exists() and WEIGHTS_PATH.exists()):
        return None
    meta = json.loads(MODEL_PATH.read_text(encoding="utf-8"))
    weights = array("b")
    weights.frombytes(WEIGHTS_PATH.read_bytes())
    if len(weights) != BUCKETS:
        raise ValueError(f"classifier weights have {len(weights)} buckets, expected {BUCKETS}")
    return Classifier(
        weights=weights,
        scale=meta["scale"],
        bias=meta["bias"],
        flag_at=meta["flag_at"],
        block_at=meta["block_at"],
    )
