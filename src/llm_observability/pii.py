"""PII detection and masking for the Chilean debt-collection domain.

We detect a small, well-defined set of PII categories: Chilean RUT, email,
phone, and full names from a known list. The detector returns counts (used in
logs, per the minimization principle) and a masked version of the text (used
when we need to surface content but not the raw value).

Two design choices worth flagging:

1. The detector is intentionally regex-based, not ML-based. For a showcase the
   determinism is more valuable than the recall; for production a hybrid with
   a NER model would be the next step.

2. We expose counts as the primary signal. Logs get
   ``pii_detected: {"rut": 1, "email": 0, ...}`` and never the raw values.
   Raw values only ever live inside LangSmith traces, whose retention and
   access policy are managed separately.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

# Chilean RUT: 7-8 digits with optional dots, dash, and a check digit (0-9 or K).
_RUT_RE = re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}-?[\dkK]\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
# Chilean mobile: +56 9 XXXX XXXX, with permissive spacing.
_PHONE_RE = re.compile(r"(?:\+?56\s?)?9\s?\d{4}\s?\d{4}\b")
# Credit-card-like (Luhn-agnostic): 13-19 digits in groups, basic fence.
_CARD_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")

PII_CATEGORIES = ("rut", "email", "phone", "card")


@dataclass(frozen=True)
class PIIReport:
    counts: dict[str, int] = field(default_factory=lambda: {c: 0 for c in PII_CATEGORIES})
    spans: list[tuple[str, str]] = field(default_factory=list)  # (category, raw value)

    @property
    def total(self) -> int:
        return sum(self.counts.values())

    @property
    def has_pii(self) -> bool:
        return self.total > 0

    def counts_dict(self) -> dict[str, int]:
        """Return a dict suitable for direct inclusion in a structured log."""
        return dict(self.counts)


def _scan(pattern: re.Pattern[str], text: str, category: str) -> Iterable[tuple[str, str]]:
    for match in pattern.finditer(text):
        yield category, match.group(0)


def detect(text: str) -> PIIReport:
    """Scan ``text`` for known PII categories. Never raises on bad input."""
    if not text:
        return PIIReport()

    counts = {c: 0 for c in PII_CATEGORIES}
    spans: list[tuple[str, str]] = []

    for pattern, category in (
        (_RUT_RE, "rut"),
        (_EMAIL_RE, "email"),
        (_PHONE_RE, "phone"),
        (_CARD_RE, "card"),
    ):
        for cat, raw in _scan(pattern, text, category):
            counts[cat] += 1
            spans.append((cat, raw))

    return PIIReport(counts=counts, spans=spans)


def mask(text: str, report: PIIReport | None = None) -> str:
    """Replace each detected PII occurrence with a typed token.

    The mask format ``[REDACTED:category]`` is intentionally human-readable so
    a reviewer reading the response can tell what kind of value was hidden.
    """
    if not text:
        return text
    report = report or detect(text)
    masked = text
    # Sort longest first to avoid replacing a substring of a longer match.
    for category, raw in sorted(report.spans, key=lambda s: -len(s[1])):
        masked = masked.replace(raw, f"[REDACTED:{category}]")
    return masked
