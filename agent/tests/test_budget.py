"""Budget degrades, it doesn't cut off."""

from agent import autonomy, budget, facts
from agent.config import CHEAP_MODEL, DRAFT_MODEL
from agent.pipeline import process
from agent.tracing import Tracer

from .conftest import TODAY, FakeLLM


def test_levels():
    assert budget.level(0, 10) == budget.NORMAL
    assert budget.level(7.49, 10) == budget.NORMAL
    assert budget.level(7.5, 10) == budget.DEGRADE
    assert budget.level(10, 10) == budget.EXHAUSTED
    assert budget.level(0, 0) == budget.EXHAUSTED


def run(level):
    lease, ledger = facts.load_data()
    llm = FakeLLM()
    r = process("The kitchen tap leaks", llm=llm, tracer=Tracer(None), states=autonomy.seed(),
                lease=lease, ledger=ledger, today=TODAY, budget_level=level)
    return r, llm


def test_normal_drafts_on_the_strong_model():
    r, llm = run(budget.NORMAL)
    assert next(c for c in llm.calls if c["schema"] == "Draft")["model"] == DRAFT_MODEL


def test_degrade_drafts_on_the_cheap_model():
    r, llm = run(budget.DEGRADE)
    assert next(c for c in llm.calls if c["schema"] == "Draft")["model"] == CHEAP_MODEL
    assert r["budget"] == {"level": "degrade", "draft_model": CHEAP_MODEL}
    assert "validation" in r  # the validator still checks the cheaper draft


def test_exhausted_still_runs_safety_and_sorting_but_no_draft():
    r, llm = run(budget.EXHAUSTED)
    assert [c["schema"] for c in llm.calls] == ["Classification"]
    assert "draft" not in r and r["decision"]["outcome"] == "held"
    assert "budget spent" in r["decision"]["reason"]


def test_exhausted_never_blocks_a_safety_alert():
    lease, ledger = facts.load_data()
    r = process("I smell gas", llm=FakeLLM(), tracer=Tracer(None), states=autonomy.seed(),
                lease=lease, ledger=ledger, today=TODAY, budget_level=budget.EXHAUSTED)
    assert r["decision"]["outcome"] == "alert"
