"""Downloads the public datasets the benchmark uses into benchmarks/raw/.

Every file is pinned to an exact upstream revision and checked against a SHA-256 in
sources.json, so the numbers in docs/benchmark.md can be reproduced and a changed or
tampered download is refused instead of silently used.

Run: python benchmarks/fetch.py
"""

from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
RAW = HERE / "raw"


def local_path(source_id: str, name: str, url: str) -> Path:
    return RAW / source_id / (name.replace("/", "__") + Path(url).suffix)


def main() -> None:
    sources = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))["sources"]
    for source in sources:
        print(f"{source['name']} ({source['license']})")
        for name, file in source["files"].items():
            target = local_path(source["id"], name, file["url"])
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                with urllib.request.urlopen(file["url"], timeout=300) as response:
                    target.write_bytes(response.read())
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
            if digest != file["sha256"]:
                target.unlink()
                sys.exit(f"  {name}: checksum mismatch, refusing to use it ({digest})")
    print("All files downloaded and verified.")


if __name__ == "__main__":
    main()
