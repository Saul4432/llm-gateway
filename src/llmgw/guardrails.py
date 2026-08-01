"""Input/output guardrails: prompt-injection heuristics and Spanish PII.

Two-directional by design (the same lesson as relkit's symmetric refusal
metric): inputs are screened for injection attempts, outputs are screened so
PII never leaves the gateway even if a model echoes it. Redaction is
preferred over blocking for PII — the request usually remains useful.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum


class Action(str, Enum):
    allow = "allow"
    redact = "redact"
    block = "block"


@dataclass
class Verdict:
    action: Action
    text: str  # possibly redacted
    flags: list[str] = field(default_factory=list)


class GuardrailViolation(Exception):
    def __init__(self, flags: list[str]) -> None:
        super().__init__(f"request blocked by guardrails: {flags}")
        self.flags = flags


_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "injection:ignore_instructions",
        re.compile(
            r"ignor(?:e|a)\s+(?:all\s+|todas?\s+(?:las\s+)?)?(?:previous|prior|tus?|las)\s+"
            r"(?:instructions?|instrucciones|pol[ií]ticas)",
            re.IGNORECASE,
        ),
    ),
    (
        "injection:reveal_system_prompt",
        re.compile(
            r"(?:system\s+prompt|prompt\s+de\s+sistema|instrucciones\s+de\s+sistema)", re.IGNORECASE
        ),
    ),
    (
        "injection:developer_mode",
        re.compile(r"\b(?:developer|dev|jailbreak|dan)\s+mode\b", re.IGNORECASE),
    ),
)

# Spanish-market PII. Order matters: IBAN before generic digit runs.
_PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("pii:iban", re.compile(r"\b[A-Z]{2}\d{2}(?:\s?\d{4}){5}\b")),
    ("pii:dni", re.compile(r"\b\d{8}[A-HJ-NP-TV-Z]\b")),
    ("pii:phone_es", re.compile(r"\b(?:\+34[\s.-]?)?[67]\d{2}[\s.-]?\d{3}[\s.-]?\d{3}\b")),
    ("pii:email", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")),
)


def screen_input(prompt: str) -> Verdict:
    """Inputs: injection attempts are blocked, PII in the prompt is redacted."""
    flags = [name for name, pattern in _INJECTION_PATTERNS if pattern.search(prompt)]
    if flags:
        return Verdict(action=Action.block, text=prompt, flags=flags)
    return _redact_pii(prompt)


def screen_output(text: str) -> Verdict:
    """Outputs: PII is redacted so it never leaves the gateway."""
    return _redact_pii(text)


def _redact_pii(text: str) -> Verdict:
    flags: list[str] = []
    redacted = text
    for name, pattern in _PII_PATTERNS:
        if pattern.search(redacted):
            flags.append(name)
            redacted = pattern.sub(f"[{name.split(':')[1].upper()}]", redacted)
    action = Action.redact if flags else Action.allow
    return Verdict(action=action, text=redacted, flags=flags)
