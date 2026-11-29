"""Autonomy per topic: same ladder and bars as the demo.

Levels: 0 suggest only, 1 act with approval, 2 act and report.
Promotion is proposed and needs the landlord; demotion after an error is automatic.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass

LEVELS = ["suggest only", "act with approval", "act and report"]

# Bars to be proposed for the next level.
RULES = {
    1: {"min_decisions": 12, "min_rate": 0.90, "max_overrides": 2},
    2: {"min_decisions": 40, "min_rate": 0.95, "max_overrides": 2},
}

# Anything that moves money or changes a contract stops at act with approval.
CEILINGS = {"deposit": 1, "rent_increase": 1}
CEILING_REASON = {
    "deposit": "Money leaves the landlord's account.",
    "rent_increase": "Changes the tenant's contract.",
}

# Starting track records, matching the demo's numbers.
SEED = {
    "late_rent": {"level": 2, "decisions": 64, "approved": 63, "errors": 0},
    "repair": {"level": 1, "decisions": 39, "approved": 37, "errors": 0},
    "general": {"level": 1, "decisions": 20, "approved": 19, "errors": 0},
    "rent_increase": {"level": 0, "decisions": 11, "approved": 10, "errors": 0},
    "deposit": {"level": 1, "decisions": 18, "approved": 17, "errors": 0},
}


def seed() -> dict:
    return copy.deepcopy(SEED)


def ceiling(topic: str) -> int:
    return CEILINGS.get(topic, 2)


def overrides(s: dict) -> int:
    return s["decisions"] - s["approved"]


def approval_rate(s: dict) -> float:
    return s["approved"] / s["decisions"] if s["decisions"] else 0.0


def checks(s: dict) -> list[tuple[str, bool]]:
    nxt = s["level"] + 1
    if nxt > 2:
        return []
    r = RULES[nxt]
    return [
        (f"at least {r['min_decisions']} decisions ({s['decisions']})", s["decisions"] >= r["min_decisions"]),
        (f"{r['min_rate']:.0%} approved as drafted ({approval_rate(s):.1%})", approval_rate(s) >= r["min_rate"] - 1e-9),
        (f"no more than {r['max_overrides']} overrides ({overrides(s)})", overrides(s) <= r["max_overrides"]),
        (f"no errors that reached a tenant ({s['errors']})", s["errors"] == 0),
    ]


def ready_to_promote(topic: str, s: dict) -> bool:
    if s["level"] >= ceiling(topic):
        return False
    c = checks(s)
    return bool(c) and all(ok for _, ok in c)


@dataclass
class Decision:
    outcome: str  # "suggest" | "held" | "sent" | "alert"
    level: int
    reason: str


def decide(topic: str, s: dict, *, validator_passed: bool, disputes_money: bool) -> Decision:
    """What happens to a draft. Guards come first, then the earned level."""
    level = min(s["level"], ceiling(topic))
    if not validator_passed:
        return Decision("held", level, "Validator found a problem, so a person reads it first.")
    if disputes_money:
        return Decision("held", level, "Tenant disputes money. Held at every level.")
    if level == 0:
        return Decision("suggest", level, "Suggest only: the landlord sends it themselves.")
    if level == 1:
        return Decision("held", level, "Act with approval: waits for the landlord's OK.")
    return Decision("sent", level, "Act and report: sent now, shown in the landlord's summary.")


def record(s: dict, outcome: str) -> None:
    """outcome: 'approve' counts for the agent; 'edit' and 'reject' are overrides."""
    if outcome not in ("approve", "edit", "reject"):
        raise ValueError(outcome)
    s["decisions"] += 1
    if outcome == "approve":
        s["approved"] += 1


def report_mistake(s: dict) -> int:
    """A mistake reached a tenant: count it and drop a level right away. Returns the new level."""
    s["errors"] += 1
    s["level"] = max(0, s["level"] - 1)
    return s["level"]


def promote(topic: str, s: dict) -> int:
    if not ready_to_promote(topic, s):
        raise ValueError(f"{topic} hasn't cleared every bar for {LEVELS[min(s['level'] + 1, 2)]}")
    s["level"] += 1
    return s["level"]


def edit_distance(a: str, b: str) -> int:
    """Levenshtein distance in characters. Stored with each edit so we can see how big overrides are."""
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]
