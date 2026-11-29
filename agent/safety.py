"""Urgent safety check in plain code. Runs before any model sees the message.

False positives are fine on purpose: a landlord getting an alert about a
beeping smoke alarm is cheap, a gas leak waiting in an approval queue is not.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# (category, pattern). English plus a few Dutch words, since the sample homes are in the Netherlands.
PATTERNS: list[tuple[str, str]] = [
    ("gas", r"\b(smell(s|ing)? (of |like )?gas|gas (smell|leak)|leak(ing)? gas|gaslucht|gaslek)\b"),
    ("carbon_monoxide", r"\b(carbon monoxide|co alarm|co detector|koolmonoxide)\b"),
    ("fire", r"\b(fire|on fire|flames?|burning smell|smoke (is )?coming|het brandt|rookt)\b"),
    ("flood", r"\b(flood(ed|ing)?|water (is )?(pouring|gushing)|burst pipe|overstroming)\b"),
    ("electrical", r"\b(electric(al)? shock|sparks?|sparking|exposed wires?|stroomschok)\b"),
    ("structural", r"\b(ceiling (has )?(collapsed|fell|falling)|wall (is )?collaps\w*)\b"),
    ("break_in", r"\b(break[- ]?in|broken into|inbraak)\b"),
]
_COMPILED = [(cat, re.compile(p, re.IGNORECASE)) for cat, p in PATTERNS]


@dataclass
class SafetyResult:
    urgent: bool
    categories: list[str] = field(default_factory=list)
    matches: list[str] = field(default_factory=list)


def check(message: str) -> SafetyResult:
    cats, hits = [], []
    for cat, rx in _COMPILED:
        m = rx.search(message)
        if m:
            cats.append(cat)
            hits.append(m.group(0))
    return SafetyResult(urgent=bool(cats), categories=cats, matches=hits)


def tenant_reply(lease: dict) -> str:
    """Fixed reply for urgent messages. Written by people, never by the model."""
    clause = next(c for c in lease["clauses"] if c["id"] == "§9.1")
    return (
        f"This sounds urgent, so I've alerted {lease['landlord']['name'].split()[0]} right now. "
        f"{clause['text']} (lease §9.1)"
    )
