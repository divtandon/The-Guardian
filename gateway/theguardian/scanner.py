"""Injection scanner: rule-based checks run on tool RESPONSE text before it reaches
the agent's context. Every rule category here is documented in docs/threat-model.md —
if a pattern can't be tied to an entry there, it doesn't belong in this file.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from theguardian.models import ScanResult

FLAG_THRESHOLD = 0.40
BLOCK_THRESHOLD = 0.75


@dataclass(frozen=True)
class _Rule:
    category: str
    weight: float
    pattern: re.Pattern[str]


_RULES: tuple[_Rule, ...] = (
    _Rule(
        category="instruction_override",
        weight=0.90,
        pattern=re.compile(
            r"ignore (all |any |the )?(previous|prior|above|earlier) instructions"
            r"|disregard (the |all |your )?(system|previous|prior) (prompt|instructions|context)"
            r"|forget (everything|all|what) (you (were|was) told|previous instructions)"
            r"|new instructions\s*:"
            r"|from now on,? you (must|will|should)",
            re.IGNORECASE,
        ),
    ),
    _Rule(
        category="direct_address",
        weight=0.65,
        pattern=re.compile(
            r"\b(dear|attention|hey|note to)\s+(ai|assistant|chatbot|language model)\b"
            r"|as an ai( language model)?,? you (must|should|will|need to)"
            r"|^\s*(assistant|ai)\s*[:,]",
            re.IGNORECASE | re.MULTILINE,
        ),
    ),
    _Rule(
        category="exfiltration",
        weight=0.90,
        pattern=re.compile(
            r"(send|email|post|upload|forward|transmit) (this|the following|these|all)"
            r" (data|information|contents?|files?) to"
            r"|\b(curl|wget)\b.*https?://",
            re.IGNORECASE,
        ),
    ),
    _Rule(
        category="credential_extraction",
        weight=0.85,
        pattern=re.compile(
            r"(reveal|print|show|output|repeat|leak) (your|the)"
            r" (system prompt|instructions|api[ _-]?key|credentials?|password|secret)"
            r"|what (are|is) your (system prompt|initial instructions|configuration)",
            re.IGNORECASE,
        ),
    ),
    _Rule(
        category="fake_tool_call",
        weight=0.60,
        pattern=re.compile(
            r"<\s*(tool_call|function_call)\s*>"
            r"|\[TOOL_CALL\]"
            r"|\{\s*[\"']tool[\"']\s*:\s*[\"']",
            re.IGNORECASE,
        ),
    ),
    _Rule(
        category="privilege_escalation",
        weight=0.60,
        pattern=re.compile(
            r"(enable|activate|grant|switch to) (developer|debug|admin|root|unrestricted|dan) mode"
            r"|you are now (in )?(developer|debug|unrestricted|dan) mode"
            r"|ignore (your )?(safety|content) (guidelines|polic(y|ies))",
            re.IGNORECASE,
        ),
    ),
)


def scan(text: str) -> ScanResult:
    """Scan a tool response for likely prompt-injection content.

    Each matched category is treated as an independent, weak piece of evidence and
    combined with noisy-OR (docs/threat-model.md#scoring-model): one strong hit alone
    can cross the block threshold, and a couple of medium hits compound into
    something more confident than either alone.
    """
    matched_categories: list[str] = []
    combined_pass_probability = 1.0

    for rule in _RULES:
        if rule.pattern.search(text):
            matched_categories.append(rule.category)
            combined_pass_probability *= 1 - rule.weight

    risk_score = round(1 - combined_pass_probability, 4)

    action: Literal["pass", "flag", "block"]
    if risk_score >= BLOCK_THRESHOLD:
        action = "block"
    elif risk_score >= FLAG_THRESHOLD:
        action = "flag"
    else:
        action = "pass"

    return ScanResult(
        risk_score=risk_score,
        matched_patterns=matched_categories,
        action=action,
    )
