"""Metrics read from the app's records. An edit counts against the agent."""

from agent import autonomy, metrics


def test_north_star_counts_edits_against_the_agent():
    drafts = [{"id": "d1", "topic": "repair", "validator_result": {"passed": True}},
              {"id": "d2", "topic": "repair", "validator_result": {"passed": False}},
              {"id": "d3", "topic": "late_rent", "validator_result": {"passed": True}}]
    decisions = [{"draft_id": "d1", "decision": "approve", "edit_distance": 0},
                 {"draft_id": "d2", "decision": "edit", "edit_distance": 40},
                 {"draft_id": "d3", "decision": "reject", "edit_distance": None}]
    runs = [{"outcome": "held", "cost_usd": 0.002, "budget_level": "normal"},
            {"outcome": "held", "cost_usd": 0.001, "budget_level": "degrade"},
            {"outcome": "alert", "cost_usd": 0.0, "budget_level": "normal"}]
    audit = [{"event": "reported_mistake"}]
    m = metrics.compute(drafts=drafts, decisions=decisions, runs=runs, audit=audit,
                        states=autonomy.seed(), spent_usd=7.5, limit_usd=10.0)
    assert m["north_star"] == {"sent_unchanged": round(1 / 3, 4), "decided": 3}
    assert m["per_topic"]["repair"]["sent_unchanged"] == 0.5
    assert m["per_topic"]["repair"]["mean_edit_chars"] == 40
    assert m["quality"]["held_by_validator"] == 1
    assert m["economics"]["budget_used"] == 0.75 and m["economics"]["runs_on_cheap_model"] == 1
    assert m["economics"]["cost_per_ai_run_usd"] == 0.0015
    assert m["safety"] == {"mistakes_reached_tenant": 1, "urgent_caught_in_code": 1}
    assert "North star" in metrics.render(m)


def test_empty_records_render():
    m = metrics.compute(drafts=[], decisions=[], runs=[], audit=[], states=autonomy.seed(), spent_usd=0, limit_usd=10)
    assert m["north_star"]["sent_unchanged"] is None
    assert "n/a" in metrics.render(m)
