"""Money and dates, calculated in code. The model only ever copies these.

Every fact carries the lease clause or ledger ids it comes from, so the draft
can cite them and the validator can check the numbers against them.
"""

from __future__ import annotations

import calendar
import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from .config import DATA_DIR

MONTHS = list(calendar.month_name)[1:]


def load_data() -> tuple[dict, dict]:
    lease = json.loads((DATA_DIR / "lease.json").read_text())
    ledger = json.loads((DATA_DIR / "ledger.json").read_text())
    return lease, ledger


def money(x: Decimal) -> str:
    return f"€{x.quantize(Decimal('0.01'), ROUND_HALF_UP):,.2f}"


def fmt_date(d: date) -> str:
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def add_working_days(start: date, days: int) -> date:
    d = start
    while days > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            days -= 1
    return d


def minus_months(d: date, months: int) -> date:
    y, m = divmod(d.year * 12 + (d.month - 1) - months, 12)
    m += 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


@dataclass
class RentStatus:
    outstanding: Decimal
    open_charges: list[dict]
    oldest_due: date | None
    days_late: int
    fee_from: date | None
    fee_applies: bool


def rent_status(lease: dict, ledger: dict, today: date) -> RentStatus:
    """Allocate payments to the oldest charges first, then look at what's still open."""
    txs = sorted(ledger["transactions"], key=lambda t: t["date"])
    paid = sum((Decimal(t["amount"]) for t in txs if t["type"] == "payment"), Decimal("0"))
    open_charges = []
    for t in (t for t in txs if t["type"] == "charge"):
        amt = Decimal(t["amount"])
        covered = min(paid, amt)
        paid -= covered
        if amt - covered > 0:
            open_charges.append({**t, "open": amt - covered})
    outstanding = sum((c["open"] for c in open_charges), Decimal("0"))
    if not open_charges:
        return RentStatus(Decimal("0"), [], None, 0, None, False)
    oldest = date.fromisoformat(open_charges[0]["date"])
    fee_from = oldest + timedelta(days=lease["late_fee_grace_days"] + 1)
    return RentStatus(
        outstanding=outstanding,
        open_charges=open_charges,
        oldest_due=oldest,
        days_late=max(0, (today - oldest).days),
        fee_from=fee_from,
        fee_applies=today >= fee_from,
    )


def increase_cap(lease: dict, today: date) -> dict:
    start = date.fromisoformat(lease["start_date"])
    anniversary = date(today.year, start.month, start.day)
    if anniversary <= today:
        anniversary = date(today.year + 1, start.month, start.day)
    rent = Decimal(lease["monthly_rent"])
    pct = Decimal(lease["rent_increase_cap_pct"])
    max_increase = (rent * pct / 100).quantize(Decimal("0.01"), ROUND_HALF_UP)
    return {
        "anniversary": anniversary,
        "pct": pct,
        "max_increase": max_increase,
        "max_new_rent": rent + max_increase,
        "notice_by": minus_months(anniversary, lease["rent_increase_notice_months"]),
    }


@dataclass
class FactSheet:
    facts: list[dict]
    known_ids: set[str]
    amounts: set[Decimal] = field(default_factory=set)
    dates: set[tuple[int, int, int]] = field(default_factory=set)  # (day, month, year)
    percents: set[Decimal] = field(default_factory=set)

    def as_text(self) -> str:
        return "\n".join(f"- [{', '.join(f['sources'])}] {f['text']}" for f in self.facts)


def build(lease: dict, ledger: dict, today: date) -> FactSheet:
    sheet = FactSheet(facts=[], known_ids={c["id"] for c in lease["clauses"]} | {t["id"] for t in ledger["transactions"]})

    def add(text: str, sources: list[str], amounts=(), dates=(), percents=()):
        sheet.facts.append({"text": text, "sources": sources})
        sheet.amounts.update(Decimal(a).quantize(Decimal("0.01")) for a in amounts)
        sheet.dates.update((d.day, d.month, d.year) for d in dates)
        sheet.percents.update(Decimal(p) for p in percents)

    rent = Decimal(lease["monthly_rent"])
    add(f"Today is {fmt_date(today)}.", ["system"], dates=[today])
    add(f"Monthly rent is {money(rent)}, due on day {lease['rent_due_day']} of each month.", ["§3.1"], amounts=[rent])

    rs = rent_status(lease, ledger, today)
    if rs.outstanding:
        ids = [c["id"] for c in rs.open_charges]
        add(f"Outstanding rent: {money(rs.outstanding)}. Oldest unpaid charge was due {fmt_date(rs.oldest_due)}, "
            f"{rs.days_late} days ago. No payment received for it.", ids, amounts=[rs.outstanding], dates=[rs.oldest_due])
        fee = Decimal(lease["late_fee"])
        if rs.fee_applies:
            add(f"The late fee of {money(fee)} applies, because payment was not received by {fmt_date(rs.fee_from - timedelta(days=1))}.",
                ["§3.4", ids[0]], amounts=[fee], dates=[rs.fee_from - timedelta(days=1)])
        else:
            last_ok = rs.fee_from - timedelta(days=1)
            add(f"If payment is received by {fmt_date(last_ok)} there is no late fee. From {fmt_date(rs.fee_from)} "
                f"a one time fee of {money(fee)} applies. Only the landlord can waive it.",
                ["§3.4", ids[0]], amounts=[fee], dates=[last_ok, rs.fee_from])
    else:
        add("No rent is outstanding.", ["§3.1"])
    last_payment = max((t for t in ledger["transactions"] if t["type"] == "payment"), key=lambda t: t["date"], default=None)
    if last_payment:
        d = date.fromisoformat(last_payment["date"])
        add(f"Last payment received: {money(Decimal(last_payment['amount']))} on {fmt_date(d)}.",
            [last_payment["id"]], amounts=[last_payment["amount"]], dates=[d])

    respond_by = add_working_days(today, lease["repair_response_working_days"])
    add(f"Repairs to heating, plumbing, electrics and roof are the landlord's job. For a defect reported today, "
        f"the landlord responds by {fmt_date(respond_by)} (2 working days), or within 24 hours if urgent.",
        ["§6.2"], dates=[respond_by])
    add("Small repairs (light bulbs, tap washers, smoke alarm batteries, drains blocked through normal use) are the tenant's job.", ["§6.3"])

    cap = increase_cap(lease, today)
    add(f"The next possible rent increase date is {fmt_date(cap['anniversary'])}. The increase is at most {cap['pct']}%, "
        f"which is at most {money(cap['max_increase'])} a month, so the rent would be at most {money(cap['max_new_rent'])}. "
        f"Written notice must reach the tenant by {fmt_date(cap['notice_by'])}. No increase has been decided yet.",
        ["§4.1"], amounts=[cap["max_increase"], cap["max_new_rent"]], dates=[cap["anniversary"], cap["notice_by"]], percents=[cap["pct"]])

    dep = next((t for t in ledger["transactions"] if t["type"] == "deposit_received"), None)
    if dep:
        d = date.fromisoformat(dep["date"])
        add(f"Deposit held: {money(Decimal(dep['amount']))}, received {fmt_date(d)}. It is returned within "
            f"{lease['deposit_return_days']} days after the keys are handed back, minus documented damage and unpaid rent.",
            ["§8.1", dep["id"]], amounts=[dep["amount"]], dates=[d])
    return sheet
