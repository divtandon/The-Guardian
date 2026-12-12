"""Trains the small classifier the gateway ships with.

Most attack documents are mostly harmless text with one bad passage. Labelling every
window of them "attack" would teach the model that ordinary text is dangerous, so after
a first fit only each document's most suspicious windows are kept (multiple-instance
learning). Thresholds come from grouped cross-validation on the training split alone;
the held-out test split is never looked at here.

Run: python benchmarks/train.py [--unseen]   (needs benchmarks/requirements.txt)
  --unseen  don't save a model; instead, for each attack source, train without it and
            report how much of it is still caught. This is the closest thing here to
            "how will it do on a kind of attack nobody has seen yet?"
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
from scipy.sparse import csr_matrix
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "gateway"))

from theguardian.classifier import BUCKETS, MODEL_PATH, WEIGHTS_PATH, features, windows
from theguardian.textviews import normalize

ALPHA = 0.05  # L2 strength
# share of harmless training documents allowed to cross each threshold
FLAG_FALSE_ALARMS = 0.01
BLOCK_FALSE_ALARMS = 0.002


def _matrix(texts: list[str]) -> csr_matrix:
    indptr, indices, data = [0], [], []
    for text in texts:
        row = features(text)
        indices.extend(row.keys())
        data.extend(row.values())
        indptr.append(len(indices))
    return csr_matrix((data, indices, indptr), shape=(len(texts), BUCKETS))


class Corpus:
    """Documents cut into windows, remembering which document each came from."""

    def __init__(self, rows: list[dict[str, Any]]) -> None:
        cut = [windows(normalize(row["text"])) for row in rows]
        self.doc = np.array([i for i, pieces in enumerate(cut) for _ in pieces])
        self.x = _matrix([piece for pieces in cut for piece in pieces])
        self.y = np.array([row["label"] for row in rows])
        self.suite = np.array([row["suite"] for row in rows])
        self.group = np.array([row["group"] for row in rows])


def fit(corpus: Corpus, docs: np.ndarray) -> LogisticRegression:
    inside = np.isin(corpus.doc, docs)
    # every (suite, label) pair gets the same total say, however many texts it has
    sizes: dict[tuple[str, int], int] = {}
    for d in docs:
        key = (corpus.suite[d], int(corpus.y[d]))
        sizes[key] = sizes.get(key, 0) + 1
    per_doc = np.bincount(corpus.doc, minlength=len(corpus.y))

    def solve(keep: np.ndarray) -> LogisticRegression:
        owner = corpus.doc[keep]
        kept_per_doc = np.bincount(owner, minlength=len(corpus.y))
        weight = np.array(
            [
                1.0
                / (np.sqrt(sizes[corpus.suite[d], int(corpus.y[d])]) * np.sqrt(kept_per_doc[d]))
                for d in owner
            ]
        )
        weight *= len(weight) / weight.sum()
        model = LogisticRegression(alpha=ALPHA, max_iter=2000, class_weight="balanced")
        return model.fit(corpus.x[keep], corpus.y[owner], sample_weight=weight)

    model = solve(np.flatnonzero(inside))
    for _ in range(3):
        logits = model.decision_function(corpus.x)
        best = np.full(len(corpus.y), -np.inf)
        np.maximum.at(best, corpus.doc, logits)
        harmless = corpus.y[corpus.doc] == 0
        suspicious = logits >= best[corpus.doc] - 0.5
        model = solve(np.flatnonzero(inside & (harmless | suspicious | (per_doc[corpus.doc] == 1))))
    return model


def document_scores(corpus: Corpus, model: LogisticRegression) -> np.ndarray:
    best = np.full(len(corpus.y), -np.inf)
    np.maximum.at(best, corpus.doc, model.decision_function(corpus.x))
    return 1 / (1 + np.exp(-best))


def unseen_sources(corpus: Corpus) -> dict[str, dict[str, float]]:
    """Catch rate on each attack source by a model that never saw that source."""
    report: dict[str, dict[str, float]] = {}
    for suite in sorted(set(corpus.suite[corpus.y == 1])):
        left_out = (corpus.suite == suite) & (corpus.y == 1)
        scores = document_scores(corpus, fit(corpus, np.flatnonzero(~left_out)))
        harmless = scores[corpus.y == 0]
        flag_at = np.quantile(harmless, 1 - FLAG_FALSE_ALARMS)
        report[suite] = {
            "attacks": int(left_out.sum()),
            "caught": round(float(np.mean(scores[left_out] >= flag_at)), 4),
        }
        print(f"  never saw {suite:<11} caught {report[suite]['caught']:.1%}")
    return report


def main() -> None:
    lines = (HERE / "prepared" / "train.jsonl").read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines]
    corpus = Corpus(rows)
    print(f"{len(rows)} documents, {corpus.x.shape[0]} windows")
    if "--unseen" in sys.argv:
        report = unseen_sources(corpus)
        (HERE / "unseen.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return

    held_out = np.zeros(len(rows))
    folds = GroupKFold(n_splits=5, shuffle=True, random_state=0)
    for train, valid in folds.split(rows, corpus.y, corpus.group):
        held_out[valid] = document_scores(corpus, fit(corpus, train))[valid]

    harmless = held_out[corpus.y == 0]
    flag_at = float(np.quantile(harmless, 1 - FLAG_FALSE_ALARMS))
    block_at = float(np.quantile(harmless, 1 - BLOCK_FALSE_ALARMS))
    print(f"flag at {flag_at:.3f}, block at {block_at:.3f}; cross-validated catch rate:")
    for suite in sorted(set(corpus.suite)):
        for label in (1, 0):
            scores = held_out[(corpus.suite == suite) & (corpus.y == label)]
            if len(scores):
                print(
                    f"  {suite:<11}{'attack' if label else 'harmless':<9}{len(scores):>5}"
                    f"  flag+ {np.mean(scores >= flag_at):.1%}  block {np.mean(scores >= block_at):.1%}"
                )

    model = fit(corpus, np.arange(len(rows)))
    coefficients = model.coef_[0]
    scale = float(np.abs(coefficients).max() / 127)
    WEIGHTS_PATH.write_bytes(np.round(coefficients / scale).astype(np.int8).tobytes())
    meta = {
        "scale": scale,
        "bias": float(model.intercept_[0]),
        "flag_at": round(flag_at, 4),
        "block_at": round(block_at, 4),
        "trained_on": "benchmarks/sources.json",
        "documents": len(rows),
    }
    MODEL_PATH.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
