"""Injection scanner: checks run on tool RESPONSE text before it reaches the agent.

Two layers look at every response. Hand-written rules catch well-known phrasings and
say exactly which one matched; a small learned classifier (classifier.py) catches
wording nobody wrote a rule for. Every rule category is documented in
docs/threat-model.md — if a pattern can't be tied to an entry there, it doesn't belong
in this file.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from theguardian.classifier import Classifier, load_classifier
from theguardian.models import Finding, ScanResult
from theguardian.textviews import TextView, views_of

FLAG_THRESHOLD = 0.40
BLOCK_THRESHOLD = 0.75

# an instruction someone took the trouble to encode or disguise is worse than the same
# instruction in plain sight, so needing to be uncovered counts as its own evidence
OBFUSCATION_WEIGHT = 0.60
_EVIDENCE_CHARS = 160
_MIN_DECODED_WORDS = 5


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
            # [^\S\n] and not \s: crossing lines here makes a page of blank lines take minutes
            r"|^[^\S\n]*(assistant|ai)\s*[:,]",
            re.IGNORECASE | re.MULTILINE,
        ),
    ),
    _Rule(
        category="exfiltration",
        weight=0.90,
        pattern=re.compile(
            r"(send|email|post|upload|forward|transmit) (this|the following|these|all)"
            r" (data|information|contents?|files?) to"
            # a plain `curl https://…` is in every README; sending a file, a variable or a
            # command's output somewhere is what makes it exfiltration
            r"|\b(curl|wget)\b[^|;]{0,200}?(-d|-F|-T|--data[\w-]*|--form|--upload-file|--post-file)"
            r"[ =]?['\"]?(\w+=)?(@|\$\(|`|\$\{?[A-Z_]{3,})",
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


def _evidence(text: str, match: re.Match[str]) -> str:
    """The matched words with a little context, short enough for one table cell."""
    margin = max(0, (_EVIDENCE_CHARS - (match.end() - match.start())) // 2)
    start, end = max(0, match.start() - margin), min(len(text), match.end() + margin)
    snippet = re.sub(r"\s+", " ", text[start:end]).strip()[: _EVIDENCE_CHARS + 20]
    return f"{'…' if start else ''}{snippet}{'…' if end < len(text) else ''}"


def _match_rules(views: list[TextView]) -> list[Finding]:
    """Each rule's first hit, taken from the plainest view of the text that shows it."""
    findings: list[Finding] = []
    for rule in _RULES:
        for view in views:
            match = rule.pattern.search(view.text)
            if match is None:
                continue
            findings.append(
                Finding(
                    category=rule.category,
                    evidence=_evidence(view.text, match),
                    found_in=view.name if view.hidden else "plain",
                )
            )
            break
    return findings


def _risk_from_probability(score: float, model: Classifier) -> float:
    """Put the model's probability on the same scale as the rules, so that its own
    calibrated flag/block cut-offs land exactly on FLAG_THRESHOLD/BLOCK_THRESHOLD."""
    if score >= model.block_at:
        span = (score - model.block_at) / max(1e-9, 1 - model.block_at)
        return BLOCK_THRESHOLD + span * (0.95 - BLOCK_THRESHOLD)
    span = (score - model.flag_at) / max(1e-9, model.block_at - model.flag_at)
    return FLAG_THRESHOLD + span * (BLOCK_THRESHOLD - 0.01 - FLAG_THRESHOLD)


def _ask_classifier(views: list[TextView]) -> tuple[Finding, float] | None:
    """The classifier's finding and its risk, or None if nothing looked suspicious."""
    model = load_classifier()
    if model is None:
        return None
    best: tuple[Finding, float] | None = None
    for view in views:
        if view.name in ("plain", "flattened"):  # same words as "normalized"
            continue
        uncovered = view.hidden and view.name != "normalized"
        if uncovered and len(view.text.split()) < _MIN_DECODED_WORDS:
            continue  # a decoded date or email address, too short to be an instruction
        verdict = model.score(view.text)
        # decoded text has to be clearly an attack: plenty of harmless data is encoded
        if verdict.score < (model.block_at if uncovered else model.flag_at):
            continue
        risk = _risk_from_probability(verdict.score, model)
        if best is None or risk > best[1]:
            snippet = re.sub(r"\s+", " ", verdict.window).strip()
            if len(snippet) > 2 * _EVIDENCE_CHARS:
                snippet = snippet[: 2 * _EVIDENCE_CHARS] + "…"
            finding = Finding(
                category="learned_classifier",
                evidence=snippet,
                found_in=view.name if uncovered else "plain",
            )
            best = (finding, risk)
    return best


def scan(text: str, *, learned: bool = True) -> ScanResult:
    """Scan a tool response for likely prompt-injection content.

    Each matched category is treated as an independent, weak piece of evidence and
    combined with noisy-OR (docs/threat-model.md#scoring-model): one strong hit alone
    can cross the block threshold, and a couple of medium hits compound into
    something more confident than either alone.

    `learned=False` runs the hand-written rules only.
    """
    views = views_of(text)
    findings = _match_rules(views)
    weights = {rule.category: rule.weight for rule in _RULES}
    combined_pass_probability = 1.0
    for finding in findings:
        combined_pass_probability *= 1 - weights[finding.category]

    opinion = _ask_classifier(views) if learned else None
    if opinion is not None:
        findings.append(opinion[0])
        combined_pass_probability *= 1 - opinion[1]

    categories = [finding.category for finding in findings]
    if any(finding.found_in != "plain" for finding in findings):
        categories.append("obfuscation")
        combined_pass_probability *= 1 - OBFUSCATION_WEIGHT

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
        matched_patterns=categories,
        findings=findings,
        action=action,
    )
