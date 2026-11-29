"""The code half of the validator: no invented amounts, dates or sources."""

from agent import validate


def test_numbers_from_facts_pass(sheet):
    reply = "Rent of €1,095.00 was due 1 December 2026. Pay by 6 December and there's no €25 fee (lease §3.4)."
    assert validate.check_numbers(reply, sheet) == []


def test_invented_amount_fails(sheet):
    issues = validate.check_numbers("The fee is €30.00 (lease §3.4).", sheet)
    assert issues and "€30.00" in issues[0]


def test_invented_date_fails(sheet):
    assert validate.check_numbers("We'll come on 12 December 2026.", sheet)
    assert validate.check_numbers("We'll come on 12 December.", sheet)


def test_day_from_the_tenants_own_message_is_allowed(sheet):
    msg = "Can I pay on the 10th?"
    assert validate.check_numbers("Paying on 10 December means the fee applies.", sheet, msg) == []


def test_invented_percentage_fails(sheet):
    assert validate.check_numbers("The rent goes up 4%.", sheet)
    assert validate.check_numbers("At most 3.5% (lease §4.1).", sheet) == []


def test_citations(sheet):
    assert validate.check_citations("See (lease §3.4).", ["§3.4"], sheet, False) == []
    assert validate.check_citations("See (lease §12.1).", ["§12.1"], sheet, False)
    assert validate.check_citations("No source here.", [], sheet, False)
    assert validate.check_citations("I'll check with Marit.", [], sheet, True) == []
    assert validate.check_citations("Listed but not shown.", ["§3.4"], sheet, False)
