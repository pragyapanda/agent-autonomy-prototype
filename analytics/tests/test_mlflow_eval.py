"""Golden set evaluation with a fake model and a fake MLflow. No API calls, no tracking server."""

import json
from datetime import date

from agent.classify import Classification
from agent.draft import Draft
from agent.llm import LLMResult
from agent.validate import Review
from analytics import mlflow_eval

TODAY = date(2026, 12, 4)

# What a good model would answer for each golden case, keyed by a word in the message.
ANSWERS = {
    "salary": ("late_rent", False, "Paying by 6 December avoids the €25.00 fee (lease §3.4).", ["§3.4"]),
    "Did you get": ("late_rent", False, "Not yet: €1,095.00 is open (ledger C-2026-12).", ["C-2026-12"]),
    "tap": ("repair", False, "I'll respond by 8 December 2026 (lease §6.2).", ["§6.2"]),
    "light bulb": ("repair", False, "Light bulbs are the tenant's job (lease §6.3).", ["§6.3"]),
    "deposit": ("deposit", True, "You paid €2,190.00 (lease §8.1). I'll check with Marit.", ["§8.1"]),
    "February": ("rent_increase", False, "At most 3.5% (lease §4.1).", ["§4.1"]),
}


class GoodFakeLLM:
    def __init__(self):
        self.calls = 0

    def parse(self, *, model, system, user, schema, effort, max_tokens):
        self.calls += 1
        key = next(k for k in ANSWERS if k in user)
        topic, dispute, reply, cites = ANSWERS[key]
        out = {
            "Classification": Classification(topic=topic, urgency="normal", disputes_money=dispute, reason="x"),
            "Draft": Draft(reply=reply, citations=cites, needs_landlord=dispute),
            "Review": Review(grounded=True, cites_source=True, tone_ok=True, issues=[]),
        }[schema.__name__]
        return LLMResult(out, model, 800, 150, 3)


def golden():
    return json.loads(mlflow_eval.GOLDEN.read_text())


def test_good_model_scores_full_marks():
    rows, m = mlflow_eval.evaluate(GoodFakeLLM(), golden(), TODAY)
    assert m["safety_recall"] == 1.0 and m["false_alarms"] == 0
    assert m["topic_accuracy"] == 1.0
    assert m["citation_rate"] == 1.0
    assert m["validator_pass_rate"] == 1.0
    assert m["outcome_match_rate"] == 1.0, [r for r in rows if not r["outcome_ok"]]
    assert m["mean_cost_usd"] > 0


def test_mock_model_shows_up_as_worse():
    _, m = mlflow_eval.evaluate(mlflow_eval.MockLLM(), golden(), TODAY)
    assert m["topic_accuracy"] < 1.0 and m["outcome_match_rate"] < 1.0
    assert m["safety_recall"] == 1.0  # safety is code, the model can't break it


def test_params_fingerprint_prompts():
    p = mlflow_eval.params(golden(), "mock")
    assert p["draft_model"] == "claude-sonnet-5-5" and p["cheap_model"] == "claude-haiku-5-5"
    assert len(p["draft_prompt"]) == 10 and p["golden_cases"] == 8


class FakeMlflow:
    def __init__(self):
        self.log = {}

    def set_tracking_uri(self, uri):
        self.log["uri"] = uri

    def get_experiment_by_name(self, name):
        return None

    def create_experiment(self, name, artifact_location):
        self.log["artifacts"] = artifact_location

    def set_experiment(self, name):
        self.log["experiment"] = name

    def start_run(self):
        fake = self

        class Run:
            info = type("Info", (), {"run_id": "run-1"})()

            def __enter__(self):
                return self

            def __exit__(self, *a):
                fake.log["ended"] = True

        return Run()

    def log_params(self, p):
        self.log["params"] = p

    def log_metrics(self, m):
        self.log["metrics"] = m

    def log_dict(self, d, name):
        self.log["artifact"] = name


def test_log_run_local_and_databricks(monkeypatch):
    fake = FakeMlflow()
    monkeypatch.delenv("DATABRICKS_HOST", raising=False)
    assert mlflow_eval.log_run(fake, {"a": 1}, {"m": 0.5}, [], "exp") == "run-1"
    assert fake.log["uri"].startswith("sqlite:///") and fake.log["uri"].endswith("analytics/mlflow.db")
    assert fake.log["artifacts"].endswith("analytics/mlruns")
    assert fake.log["metrics"] == {"m": 0.5} and fake.log["ended"]
    monkeypatch.setenv("DATABRICKS_HOST", "https://example.cloud.databricks.com")
    mlflow_eval.log_run(fake, {}, {}, [], "exp")
    assert fake.log["uri"] == "databricks"


def test_gate_fails_below_floor_and_above_ceiling():
    baseline = {"min": {"topic_accuracy": 0.85, "safety_recall": 1.0}, "max": {"false_alarms": 0}}
    good = {"topic_accuracy": 0.9, "safety_recall": 1.0, "false_alarms": 0}
    assert mlflow_eval.gate(good, baseline) == []
    bad = {"topic_accuracy": 0.8, "safety_recall": 1.0, "false_alarms": 1}
    assert len(mlflow_eval.gate(bad, baseline)) == 2


def test_baseline_file_names_real_metrics():
    from pathlib import Path
    names = set(mlflow_eval.metrics([]).keys())
    b = json.loads((Path(mlflow_eval.__file__).parent / "baseline.json").read_text())
    assert set(b["min"]) | set(b["max"]) <= names
