"""Scan any text, browse real examples, and read the published benchmark."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field
from theguardian.scanner import scan

router = APIRouter(prefix="/api", tags=["scanning"])

DATA = Path(__file__).parent.parent / "data"


class ScanRequest(BaseModel):
    text: str = Field(max_length=20_000)


@lru_cache(maxsize=2)
def load_data(name: str) -> Any:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


@router.post("/scan")
def scan_text(body: ScanRequest) -> dict[str, Any]:
    """The same function the gateway runs on every tool response. Nothing is stored."""
    return {
        **scan(body.text).model_dump(),
        # what the older hand-written rules alone would have decided
        "rules_only": scan(body.text, learned=False).action,
    }


@router.get("/examples")
def examples() -> dict[str, Any]:
    return {"items": load_data("examples.json")["examples"]}


@router.get("/benchmark")
def benchmark() -> Any:
    return load_data("benchmark.json")
