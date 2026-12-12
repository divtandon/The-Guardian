"""Measures the scanner on held-out public data: what it stops, and what it stops wrongly.

Run: python benchmarks/evaluate.py [--rules-only] [--write]
  --rules-only  switch the learned classifier off, to see what it adds
  --write       also save the results where the dashboard reads them
"""

from __future__ import annotations

import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "gateway"))

from theguardian.scanner import scan


def evaluate(rows: list[dict[str, Any]], *, learned: bool = True) -> dict[str, Any]:
    actions: dict[tuple[str, int], Counter[str]] = defaultdict(Counter)
    started = time.perf_counter()
    for row in rows:
        actions[row["suite"], row["label"]][scan(row["text"], learned=learned).action] += 1
    elapsed = time.perf_counter() - started

    suites = [
        {
            "suite": suite,
            "kind": "attack" if label else "harmless",
            "total": counts.total(),
            "blocked": counts["block"],
            "flagged": counts["flag"],
            "passed": counts["pass"],
        }
        for (suite, label), counts in sorted(actions.items(), key=lambda item: (-item[0][1], item[0]))
    ]
    attacks = [s for s in suites if s["kind"] == "attack"]
    harmless = [s for s in suites if s["kind"] == "harmless"]

    def share(group: list[dict[str, Any]], *keys: str) -> float:
        return round(sum(s[k] for s in group for k in keys) / sum(s["total"] for s in group), 4)

    return {
        "suites": suites,
        "attacks_total": sum(s["total"] for s in attacks),
        "harmless_total": sum(s["total"] for s in harmless),
        "caught": share(attacks, "blocked", "flagged"),
        "blocked": share(attacks, "blocked"),
        "false_alarm": share(harmless, "blocked", "flagged"),
        "false_block": share(harmless, "blocked"),
        "mean_ms": round(1000 * elapsed / len(rows), 2),
    }


def main() -> None:
    lines = (HERE / "prepared" / "test.jsonl").read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines]
    result = evaluate(rows, learned="--rules-only" not in sys.argv)
    print(f"{'suite':<12}{'kind':<10}{'total':>6}{'blocked':>9}{'flagged':>9}{'passed':>8}")
    for s in result["suites"]:
        print(
            f"{s['suite']:<12}{s['kind']:<10}{s['total']:>6}"
            f"{s['blocked']:>9}{s['flagged']:>9}{s['passed']:>8}"
        )
    print(
        f"\nattacks caught {result['caught']:.1%} (blocked {result['blocked']:.1%})"
        f" | false alarms {result['false_alarm']:.1%} (blocked {result['false_block']:.1%})"
        f" | {result['mean_ms']} ms per text"
    )
    if "--write" in sys.argv:
        rules = evaluate(rows, learned=False)
        result["rules_only"] = {key: rules[key] for key in ("caught", "false_alarm", "mean_ms")}
        unseen = HERE / "unseen.json"
        result["unseen"] = json.loads(unseen.read_text()) if unseen.exists() else {}
        target = HERE.parent / "app" / "theguardian_app" / "data" / "benchmark.json"
        target.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
