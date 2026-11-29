"""Money and dates are calculated here, in code. These are the numbers the model may copy."""

from datetime import date
from decimal import Decimal

from agent import facts


def test_money_and_date_format():
    assert facts.money(Decimal("1095")) == "€1,095.00"
    assert facts.money(Decimal("38.325")) == "€38.33"  # half up, not banker's rounding
    assert facts.fmt_date(date(2026, 12, 1)) == "1 December 2026"


def test_rent_status_on_sample_data(data):
    lease, ledger = data
    rs = facts.rent_status(lease, ledger, date(2026, 12, 4))
    assert rs.outstanding == Decimal("1095.00")
    assert rs.days_late == 3
    assert rs.fee_from == date(2026, 12, 7)  # 5 grace days after the 1st
    assert not rs.fee_applies
    assert facts.rent_status(lease, ledger, date(2026, 12, 7)).fee_applies


def test_partial_payments_go_to_the_oldest_charge_first(data):
    lease, _ = data
    ledger = {"transactions": [
        {"id": "C-1", "date": "2026-10-01", "type": "charge", "amount": "1000.00"},
        {"id": "C-2", "date": "2026-11-01", "type": "charge", "amount": "1000.00"},
        {"id": "T-1", "date": "2026-11-03", "type": "payment", "amount": "1500.00"},
    ]}
    rs = facts.rent_status(lease, ledger, date(2026, 11, 20))
    assert rs.outstanding == Decimal("500.00")
    assert [c["id"] for c in rs.open_charges] == ["C-2"]
    assert rs.days_late == 19


def test_nothing_outstanding(data):
    lease, _ = data
    ledger = {"transactions": [{"id": "C-1", "date": "2026-11-01", "type": "charge", "amount": "10"},
                               {"id": "T-1", "date": "2026-11-01", "type": "payment", "amount": "10"}]}
    rs = facts.rent_status(lease, ledger, date(2026, 11, 20))
    assert rs.outstanding == 0 and rs.days_late == 0 and not rs.fee_applies


def test_working_days_skip_weekends():
    assert facts.add_working_days(date(2026, 12, 4), 2) == date(2026, 12, 8)  # Friday to Tuesday
    assert facts.add_working_days(date(2026, 12, 7), 2) == date(2026, 12, 9)  # Monday to Wednesday


def test_month_arithmetic_clamps_to_month_end():
    assert facts.minus_months(date(2027, 3, 31), 1) == date(2027, 2, 28)
    assert facts.minus_months(date(2027, 2, 1), 1) == date(2027, 1, 1)
    assert facts.minus_months(date(2027, 1, 15), 2) == date(2026, 11, 15)


def test_rent_increase_cap(data):
    lease, _ = data
    cap = facts.increase_cap(lease, date(2026, 12, 4))
    assert cap["anniversary"] == date(2027, 2, 1)
    assert cap["max_increase"] == Decimal("38.33")
    assert cap["max_new_rent"] == Decimal("1133.33")
    assert cap["notice_by"] == date(2027, 1, 1)
    # On the anniversary itself, the next one is a year later.
    assert facts.increase_cap(lease, date(2027, 2, 1))["anniversary"] == date(2028, 2, 1)


def test_fact_sheet_lists_allowed_values(sheet):
    assert Decimal("25.00") in sheet.amounts and Decimal("1133.33") in sheet.amounts
    assert (7, 12, 2026) in sheet.dates and (8, 12, 2026) in sheet.dates
    assert "§3.4" in sheet.known_ids and "C-2026-12" in sheet.known_ids
