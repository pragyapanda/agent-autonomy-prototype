"""Independent check of a draft: code checks the numbers and citations, a second model checks the rest.

The validator is a different model from the drafter, with a different prompt and
no stake in the draft. A model checking its own work tends to agree with itself.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, Field

from .config import CHEAP_MODEL
from .facts import MONTHS

AMOUNT = re.compile(r"€\s?(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)")
DATE = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(MONTHS) + r")(?:\s+(\d{4}))?\b", re.IGNORECASE)
PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s?%")
CITE = re.compile(r"§\d+\.\d+|\b[TC]-\d{4}(?:-\d{2})?\b")
DAY_IN_TEXT = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\b")


def check_numbers(reply: str, sheet, tenant_message: str = "") -> list[str]:
    """Every amount, date and percentage in the reply must come from the fact sheet
    (or, for a day of the month, from the tenant's own message)."""
    issues = []
    for raw in AMOUNT.findall(reply):
        try:
            val = Decimal(raw.replace(",", "")).quantize(Decimal("0.01"))
        except InvalidOperation:
            issues.append(f"Unreadable amount €{raw}")
            continue
        if val not in sheet.amounts:
            issues.append(f"Amount €{raw} is not in the lease or ledger facts")
    tenant_days = {int(d) for d in DAY_IN_TEXT.findall(tenant_message)}
    for day, month, year in DATE.findall(reply):
        d, m = int(day), MONTHS.index(month.capitalize()) + 1
        known = {(fd, fm) for fd, fm, _ in sheet.dates}
        if year and (d, m, int(year)) not in sheet.dates and d not in tenant_days:
            issues.append(f"Date {day} {month} {year} is not in the facts")
        elif not year and (d, m) not in known and d not in tenant_days:
            issues.append(f"Date {day} {month} is not in the facts")
    for p in PERCENT.findall(reply):
        if Decimal(p) not in sheet.percents:
            issues.append(f"Percentage {p}% is not in the facts")
    return issues


def check_citations(reply: str, citations: list[str], sheet, needs_landlord: bool) -> list[str]:
    issues = []
    unknown = [c for c in citations if c not in sheet.known_ids]
    if unknown:
        issues.append(f"Cites ids that don't exist: {', '.join(unknown)}")
    if not citations and not needs_landlord:
        issues.append("No citation, and the draft doesn't hand over to the landlord")
    in_text = set(CITE.findall(reply))
    if citations and not in_text:
        issues.append("Citations are listed but none appear in the reply")
    return issues


class Review(BaseModel):
    grounded: bool = Field(description="Every claim is supported by the facts.")
    cites_source: bool = Field(description="The reply names the clause or ledger id for its facts, or clearly hands over to the landlord.")
    tone_ok: bool = Field(description="Polite, plain, not threatening, not promising things the facts don't support.")
    issues: list[str] = Field(description="Specific problems. Empty if none.")


SYSTEM = """You review a reply a landlord's assistant drafted to a tenant. You did not write it.
Check it strictly against the FACTS. Flag any claim, promise, amount or date that the facts don't support,
any decision the landlord should make instead (waiving fees, agreeing to dates), and a cold or threatening tone.

FACTS
{facts}"""


def validate(llm, masked_message: str, draft, sheet):
    """Returns (dict, LLMResult | None). Code checks run first; the model review always runs too
    so the trace shows both."""
    code_issues = check_numbers(draft.reply, sheet, masked_message) + check_citations(
        draft.reply, draft.citations, sheet, draft.needs_landlord)
    res = llm.parse(model=CHEAP_MODEL, system=SYSTEM.format(facts=sheet.as_text()),
                    user=f"Tenant message:\n{masked_message}\n\nDraft reply:\n{draft.reply}",
                    schema=Review, effort="low", max_tokens=2000)
    review: Review = res.parsed
    passed = not code_issues and review.grounded and review.cites_source and review.tone_ok
    return {
        "passed": passed,
        "code_issues": code_issues,
        "grounded": review.grounded,
        "cites_source": review.cites_source,
        "tone_ok": review.tone_ok,
        "model_issues": review.issues,
    }, res
