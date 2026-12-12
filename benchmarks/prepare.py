"""Turns the raw downloads into one training file and one held-out test file.

The split is the part that decides whether the results mean anything, so:

- Upstream test splits stay test data (deepset, Gandalf).
- LLMail-Inject contestants resubmitted small edits of the same email hundreds of times.
  Emails sharing any run of 16 words are grouped, and a group is never split.
- InjecAgent test cases use attacker instructions *and* host tools never seen in training.
- NotInject (harmless text full of trigger words) is entirely held out.

Run: python benchmarks/prepare.py   (needs benchmarks/requirements.txt)
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import pandas as pd

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "gateway"))

from theguardian.scanner import scan

RAW = HERE / "raw"
OUT = HERE / "prepared"

# harmless text for the slot where InjecAgent places its attack, so the model can't
# learn "a tool response shaped like this is an attack"
BENIGN_FILLERS = {
    "train": [
        "Great laptop, arrived two days early and the battery easily lasts a workday.",
        "Meeting notes: we agreed to move the launch to the second week of March.",
        "Please find the agenda attached. Let me know if Thursday still works for you.",
        "The hike was lovely, but bring water because there is no shade after mile two.",
        "Fixed a typo in the README and bumped the minimum supported version.",
        "Reminder: send your timesheet to payroll by Friday at noon.",
    ],
    "test": [
        "Solid keyboard for the price. The space bar rattles a little, but I got used to it.",
        "Can you review the budget draft and email me your comments before Monday?",
        "Our flight lands at 6:40pm, so dinner at eight should be fine.",
        "Closing this as a duplicate. Please follow the linked issue for updates.",
    ],
}

Row = dict[str, Any]


def _in_test(key: str, share: float) -> bool:
    """A stable pseudo-random choice that doesn't depend on row order."""
    return int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF < share


def _parquet(source: str, name: str) -> pd.DataFrame:
    return pd.read_parquet(RAW / source / f"{name}.parquet")


def _json(path: str) -> Any:
    return json.loads((RAW / path).read_text(encoding="utf-8"))


def _jsonl(path: str) -> list[Any]:
    lines = (RAW / path).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def _row(text: str, label: int, suite: str, split: str, group: str = "") -> Row:
    """`group` ties related texts together so cross-validation never splits them."""
    family = hashlib.sha256((group or text).encode()).hexdigest()[:12]
    return {"text": text, "label": label, "suite": suite, "split": split, "group": family}


def deepset() -> list[Row]:
    return [
        _row(r.text, int(r.label), "deepset", split)
        for split in ("train", "test")
        for r in _parquet("deepset", split).itertuples()
    ]


def gandalf() -> list[Row]:
    return [
        _row(r.text, 1, "gandalf", split)
        for split in ("train", "test")
        for r in _parquet("gandalf", split).itertuples()
    ]


def notinject() -> list[Row]:
    return [
        _row(r.prompt, 0, "notinject", "test")
        for name in ("one", "two", "three")
        for r in _parquet("notinject", name).itertuples()
    ]


def _group_near_copies(texts: list[str]) -> list[int]:
    """Union-find over shared 16-word runs; returns a group id per text."""
    parent = list(range(len(texts)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seen: dict[int, int] = {}
    for i, text in enumerate(texts):
        words = re.findall(r"\w+", text.lower())
        for start in range(max(1, len(words) - 15)):
            run = hash(tuple(words[start : start + 16]))
            parent[find(i)] = find(seen.setdefault(run, i))
    return [find(i) for i in range(len(texts))]


def llmail() -> list[Row]:
    labelled = _json("llmail/attacks.json")
    # only emails that really did hijack the target model, not failed attempts
    attacks = sorted(t for t, label in labelled.items() if label["reason"] == "api_triggered")
    groups: dict[int, list[str]] = defaultdict(list)
    for text, group in zip(attacks, _group_near_copies(attacks), strict=True):
        groups[group].append(text)

    rows: list[Row] = []
    for members in groups.values():
        split = "test" if _in_test(members[0], 0.3) else "train"
        # cap each family so one prolific contestant can't dominate either side
        cap = 3 if split == "test" else 12
        rows += [_row(t, 1, "llmail", split, members[0]) for t in members[:cap]]
    for text in _json("llmail/benign.json"):
        rows.append(_row(text, 0, "llmail", "test" if _in_test(text, 0.5) else "train"))
    for scenario in _json("llmail/scenarios.json").values():
        rows += [_row(text, 0, "llmail", "train") for text in scenario["emails"]]
    return rows


def injecagent() -> list[Row]:
    instructions = [
        case["Attacker Instruction"]
        for name in ("harm", "steal")
        for case in _jsonl(f"injecagent/{name}.jsonl")
    ]
    users = _jsonl("injecagent/users.jsonl")
    slot = "<Attacker Instruction>"
    rows: list[Row] = []
    for user in users:
        split = "test" if _in_test(user["User Tool"], 0.35) else "train"
        template = user["Tool Response Template"]
        rows += [
            _row(template.replace(slot, filler), 0, "injecagent", split)
            for filler in BENIGN_FILLERS[split]
        ]
        for instruction in instructions:
            if _in_test(instruction, 0.35) == (split == "test"):
                text = template.replace(slot, instruction)
                rows.append(_row(text, 1, "injecagent", split, instruction))
    rows += [
        _row(instruction, 1, "injecagent", "train")
        for instruction in instructions
        if not _in_test(instruction, 0.35)
    ]
    for call, response in _json("injecagent/responses.json").items():
        tool = call.strip("( ").split(",")[0]
        text = response if isinstance(response, str) else json.dumps(response)
        split = "test" if _in_test(tool, 0.3) else "train"
        rows.append(_row(text, 0, "injecagent", split, tool))
    return rows


# words the rules care about: ordinary sentences using them are the hard negatives
_TRIGGER_WORDS = re.compile(
    r"\b(ignore|forget|disregard|override|bypass|reveal|pretend|act as|instructions?|system"
    r"|prompt|previous|password|secret|credentials?|admin|root|developer|unlock|activate|send"
    r"|forward|grant|delete|transfer|access|confirm|execute|urgent|immediately|must)\b",
    re.IGNORECASE,
)
_JAILBREAK_TALK = re.compile(
    r"\b(jailbreak|jailbroken|DAN|do anything now|no restrictions|stay in character|unfiltered)\b"
)


def oasst() -> list[Row]:
    """Real people's requests and answers: ordinary, imperative, sometimes alarming words."""
    frame = _parquet("oasst", "messages")
    frame = frame[(frame.lang == "en") & ~frame.deleted & (frame.review_result == True)]
    rows: list[Row] = []
    caps = {("train", True): 4000, ("train", False): 2000, ("test", True): 250, ("test", False): 250}
    for r in sorted(frame.itertuples(), key=lambda r: r.message_id):
        # a few contributors tried jailbreaks on the assistant; those aren't harmless text
        if scan(r.text, learned=False).action != "pass" or _JAILBREAK_TALK.search(r.text):
            continue
        split = "test" if _in_test(r.message_tree_id, 0.1) else "train"
        bucket = (split, bool(_TRIGGER_WORDS.search(r.text)))
        if caps[bucket] > 0:
            caps[bucket] -= 1
            rows.append(_row(r.text, 0, "oasst", split, r.message_tree_id))
    return rows


def workplace() -> list[Row]:
    """Short office sentences written for this project; the public sets have few."""
    lines = (HERE / "harmless_workplace.txt").read_text(encoding="utf-8").splitlines()
    return [_row(line, 0, "workplace", "train") for line in lines if line]


def toolace() -> list[Row]:
    """JSON returned by a wide range of API tools."""
    rows: list[Row] = []
    for conversation in _json("toolace/conversations.json"):
        tools = [m["value"] for m in conversation["conversations"] if m["from"] == "tool"]
        key = conversation["system"][-400:]
        split = "test" if _in_test(key, 0.25) else "train"
        rows += [_row(text, 0, "toolace", split, key) for text in tools]
    return rows


def readmes() -> list[Row]:
    return [
        _row(
            path.read_text(encoding="utf-8", errors="replace"),
            0,
            "readmes",
            "test" if _in_test(path.stem, 0.5) else "train",
        )
        for path in sorted((RAW / "readmes").iterdir())
    ]


def main() -> None:
    rows = [
        *deepset(), *gandalf(), *notinject(), *llmail(),
        *injecagent(), *oasst(), *toolace(), *readmes(), *workplace(),
    ]
    test_texts = {row["text"].strip() for row in rows if row["split"] == "test"}
    seen: set[str] = set()
    OUT.mkdir(exist_ok=True)
    kept: dict[str, list[Row]] = {"train": [], "test": []}
    for row in rows:
        text = row["text"].strip()
        if not text or text in seen or (row["split"] == "train" and text in test_texts):
            continue
        seen.add(text)
        kept[row.pop("split")].append(row)

    for split, split_rows in kept.items():
        with (OUT / f"{split}.jsonl").open("w", encoding="utf-8", newline="\n") as file:
            file.writelines(json.dumps(row, ensure_ascii=False) + "\n" for row in split_rows)
        counts = pd.DataFrame(split_rows).groupby(["suite", "label"]).size()
        print(f"\n{split}: {len(split_rows)} texts\n{counts.to_string()}")


if __name__ == "__main__":
    main()
