"""The CLI flow with a fake model and scripted landlord input."""

import json

from agent import run

from .conftest import FakeLLM


def setup(monkeypatch, tmp_path, answers):
    state = tmp_path / "state.json"
    monkeypatch.setattr(run, "STATE_FILE", state)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    for k in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr("agent.llm.LLM", lambda: FakeLLM())
    it = iter(answers)
    monkeypatch.setattr("builtins.input", lambda *_: next(it))
    return state


def test_approve_updates_record_and_suggests_promotion(monkeypatch, tmp_path, capsys):
    state = setup(monkeypatch, tmp_path, ["a"])
    assert run.main(["The kitchen tap leaks"]) == 0
    out = capsys.readouterr().out
    assert "Tracing: off" in out and "HELD" in out and "--promote repair" in out
    data = json.loads(state.read_text())
    repair = next(r for r in data["autonomy_state"] if r["topic"] == "repair")
    assert repair["decisions"] == 40 and repair["approved"] == 38
    assert data["landlord_decisions"][0]["decision"] == "approve"
    assert run.main(["--promote", "repair"]) == 0
    assert "repair promoted to act and report" in capsys.readouterr().out


def test_edit_counts_as_override_with_distance(monkeypatch, tmp_path, capsys):
    state = setup(monkeypatch, tmp_path, ["e", "Hi Ilse, the plumber comes Tuesday.", ""])
    run.main(["The kitchen tap leaks"])
    data = json.loads(state.read_text())
    d = data["landlord_decisions"][0]
    assert d["decision"] == "edit" and d["edit_distance"] > 0
    assert data["drafts"][0]["status"] == "sent"
    assert "Counted as an override" in capsys.readouterr().out


def test_safety_message_alerts_without_prompt(monkeypatch, tmp_path, capsys):
    state = setup(monkeypatch, tmp_path, [])
    run.main(["I smell gas in the hallway"])
    out = capsys.readouterr().out
    assert "LANDLORD ALERTED" in out and "0800 9009" in out
    assert json.loads(state.read_text())["audit_log"][0]["event"] == "safety_alert"


def test_spent_budget_skips_the_draft(monkeypatch, tmp_path, capsys):
    state = setup(monkeypatch, tmp_path, [])
    monkeypatch.setenv("LINTEL_MONTHLY_BUDGET_USD", "0")
    assert run.main(["The kitchen tap leaks"]) == 0
    out = capsys.readouterr().out
    assert "exhausted" in out and "budget spent" in out
    data = json.loads(state.read_text())
    assert data["run_costs"][0]["budget_level"] == "exhausted" and "drafts" not in data
    assert data["audit_log"][-1]["event"] == "budget_spent"


def test_metrics_command(monkeypatch, tmp_path, capsys):
    setup(monkeypatch, tmp_path, ["a"])
    run.main(["The kitchen tap leaks"])
    capsys.readouterr()
    assert run.main(["--metrics"]) == 0
    out = capsys.readouterr().out
    assert "drafts sent unchanged: 100% of 1 decided" in out and "Economics" in out
