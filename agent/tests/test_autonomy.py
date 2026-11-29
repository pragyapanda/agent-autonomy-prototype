import pytest

from agent import autonomy


def s(level, decisions, approved, errors=0):
    return {"level": level, "decisions": decisions, "approved": approved, "errors": errors}


def test_seed_matches_demo_path():
    st = autonomy.seed()
    assert not autonomy.ready_to_promote("repair", st["repair"])  # 39 decisions, needs 40
    autonomy.record(st["repair"], "approve")  # 40 decisions, 38 approved = 95%, 2 overrides
    assert autonomy.ready_to_promote("repair", st["repair"])
    assert autonomy.promote("repair", st["repair"]) == 2


def test_each_bar_blocks_promotion():
    assert autonomy.ready_to_promote("repair", s(0, 12, 11))          # 91.7%, 1 override
    assert not autonomy.ready_to_promote("repair", s(0, 11, 11))      # too few decisions
    assert not autonomy.ready_to_promote("repair", s(0, 20, 17))      # 85%
    assert not autonomy.ready_to_promote("repair", s(1, 100, 97))     # 97% but 3 overrides
    assert not autonomy.ready_to_promote("repair", s(0, 12, 12, 1))   # an error
    assert not autonomy.ready_to_promote("repair", s(2, 100, 100))    # already at the top


def test_money_topics_are_capped_at_act_with_approval():
    perfect = s(1, 500, 500)
    assert not autonomy.ready_to_promote("deposit", perfect)
    assert not autonomy.ready_to_promote("rent_increase", perfect)
    with pytest.raises(ValueError):
        autonomy.promote("deposit", perfect)
    # Even if stored state says level 2, decisions never go past the ceiling.
    d = autonomy.decide("deposit", s(2, 500, 500), validator_passed=True, disputes_money=False)
    assert d.outcome == "held"


def test_decide_outcomes():
    ok = dict(validator_passed=True, disputes_money=False)
    assert autonomy.decide("repair", s(0, 0, 0), **ok).outcome == "suggest"
    assert autonomy.decide("repair", s(1, 0, 0), **ok).outcome == "held"
    assert autonomy.decide("repair", s(2, 0, 0), **ok).outcome == "sent"


def test_guards_hold_at_every_level():
    top = s(2, 100, 100)
    assert autonomy.decide("late_rent", top, validator_passed=False, disputes_money=False).outcome == "held"
    assert autonomy.decide("late_rent", top, validator_passed=True, disputes_money=True).outcome == "held"


def test_edits_and_rejections_are_overrides():
    st = s(1, 10, 10)
    autonomy.record(st, "edit")
    autonomy.record(st, "reject")
    autonomy.record(st, "approve")
    assert st["decisions"] == 13 and st["approved"] == 11 and autonomy.overrides(st) == 2
    with pytest.raises(ValueError):
        autonomy.record(st, "maybe")


def test_mistake_demotes_immediately_and_blocks_promotion():
    st = s(2, 64, 63)
    assert autonomy.report_mistake(st) == 1
    assert st["errors"] == 1 and not autonomy.ready_to_promote("late_rent", st)
    st0 = s(0, 5, 5)
    assert autonomy.report_mistake(st0) == 0  # can't go below suggest only


def test_edit_distance():
    assert autonomy.edit_distance("kitten", "sitting") == 3
    assert autonomy.edit_distance("same", "same") == 0
    assert autonomy.edit_distance("", "abc") == 3
