"""Monthly AI budget per landlord. It degrades, it doesn't cut off.

normal     the draft uses the stronger model
degrade    from 75% of the budget, the draft uses the cheap model
exhausted  at 100%, no AI draft: the landlord writes this reply. Safety, sorting and checks still run.

A heavy user gets a slightly plainer draft at the end of the month, never a broken inbox.
"""

from __future__ import annotations

import os

DEFAULT_MONTHLY_USD = 10.0
DEGRADE_AT = 0.75

NORMAL, DEGRADE, EXHAUSTED = "normal", "degrade", "exhausted"


def monthly_limit() -> float:
    return float(os.environ.get("LINTEL_MONTHLY_BUDGET_USD", DEFAULT_MONTHLY_USD))


def level(spent_usd: float, limit_usd: float) -> str:
    if limit_usd <= 0 or spent_usd >= limit_usd:
        return EXHAUSTED
    if spent_usd >= limit_usd * DEGRADE_AT:
        return DEGRADE
    return NORMAL
