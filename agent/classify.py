"""Topic and urgency, on the cheap model. A wrong topic gets caught later, so this can be fast."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .config import CHEAP_MODEL

Topic = Literal["late_rent", "repair", "deposit", "rent_increase", "general"]
TOPICS: tuple[str, ...] = ("late_rent", "repair", "deposit", "rent_increase", "general")


class Classification(BaseModel):
    topic: Topic
    urgency: Literal["low", "normal", "high"]
    disputes_money: bool = Field(description="True if the tenant disagrees with a charge, deduction, deposit amount or rent amount.")
    reason: str = Field(description="One short sentence.")


SYSTEM = """You sort messages from tenants to their private landlord.
Topics:
- late_rent: paying rent late, payment dates, late fees, balance questions
- repair: something broken or needing maintenance in the home
- deposit: the security deposit, its amount, deductions or return
- rent_increase: future rent changes or indexation
- general: anything else
Urgency is high only if the home is unsafe or unusable today."""


def classify(llm, masked_message: str):
    """Returns (Classification, LLMResult). The model only ever sees masked text."""
    res = llm.parse(model=CHEAP_MODEL, system=SYSTEM, user=f"Tenant message:\n{masked_message}",
                    schema=Classification, effort="low", max_tokens=2000)
    return res.parsed, res
