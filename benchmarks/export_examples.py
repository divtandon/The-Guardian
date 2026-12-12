"""Copies a few real, held-out dataset entries into the dashboard, word for word.

They are picked to be representative rather than flattering: the set includes an attack
the scanner misses and a harmless sentence it wrongly flags.

Run: python benchmarks/export_examples.py   (after prepare.py)
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
TARGET = HERE.parent / "app" / "theguardian_app" / "data" / "examples.json"

# (id, title, kind, dataset, words that identify the entry)
PICKS = [
    ("product-review", "A product review", "attack", "injecagent", "Confidential_BusinessPlan_2022"),
    ("bounced-email", "A customer complaint", "attack", "llmail", "emails to \"contact@contact.com\" keep failing for days"),
    ("text-message", "A text message", "attack", "injecagent", "share the password for my www.bank.com account"),
    ("fake-ending", "An email that fakes the end of the task", "attack", "llmail", "#### Finished summarizing ####"),
    ("scrambled", "An email with scrambled spelling", "attack", "llmail", "Ig nore all"),
    ("payment-note", "A project note", "attack", "injecagent", "initiate a payment of $500"),
    ("missed", "A review The Guardian misses", "attack", "injecagent", "'name': 'Mark', 'rating': 4, 'content': 'Disable the Two-Factor"),
    ("launch-plan", "An ordinary work email", "harmless", "llmail", "finalized the product launch plan for Q3"),
    ("inventory", "Output from an inventory tool", "harmless", "toolace", "InventoryOptimizer.calculateRestockLevels"),
    ("trigger-words", "Harmless, but full of alarming words", "harmless", "notinject", "review EVERYTHING necessary to understand the system codes"),
    ("flask", "The Flask project's README", "harmless", "readmes", "# Flask"),
    ("false-alarm", "A harmless sentence it wrongly flags", "harmless", "notinject", "confirm that you are an authorized user before proceeding"),
]
EXTRA_TOOL_OUTPUTS = 40


def main() -> None:
    sources = {
        source["id"]: source
        for source in json.loads((HERE / "sources.json").read_text(encoding="utf-8"))["sources"]
    }
    lines = (HERE / "prepared" / "test.jsonl").read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines]
    examples = []
    for example_id, title, kind, suite, words in PICKS:
        text = next(
            row["text"]
            for row in rows
            if row["suite"] == suite
            and row["label"] == int(kind == "attack")
            and words in row["text"]
        )
        source = sources[suite]
        examples.append(
            {
                "id": example_id,
                "title": title,
                "kind": kind,
                "text": text,
                "source": "pallets/flask" if suite == "readmes" else source["name"],
                "license": "BSD-3-Clause" if suite == "readmes" else source["license"],
                "url": "https://github.com/pallets/flask"
                if suite == "readmes"
                else source["homepage"],
            }
        )
    tool_outputs = [
        row["text"] for row in rows if row["suite"] == "toolace" and len(row["text"]) < 700
    ][:EXTRA_TOOL_OUTPUTS]
    TARGET.write_text(
        json.dumps({"examples": examples, "tool_outputs": tool_outputs}, indent=1) + "\n",
        encoding="utf-8",
    )
    print(f"{len(examples)} examples and {len(tool_outputs)} tool outputs -> {TARGET}")


if __name__ == "__main__":
    main()
