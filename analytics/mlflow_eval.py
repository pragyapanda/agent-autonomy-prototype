"""Next step, not in production: compare prompt or model changes on a golden set before release.

Runs every golden tenant message through the real pipeline and logs one MLflow run:
params (models, prompt fingerprints, golden set size) and metrics (topic accuracy,
safety recall, citation rate, validator pass rate, outcome match, cost and latency).

  python -m analytics.mlflow_eval            real model calls (needs ANTHROPIC_API_KEY)
  python -m analytics.mlflow_eval --mock     fixed fake outputs, to check the wiring for free
  python -m analytics.mlflow_eval --gate     exit 1 if any metric falls below analytics/baseline.json (used in CI)

Tracking goes to a local SQLite file (analytics/mlflow.db) unless DATABRICKS_HOST is set,
in which case it goes to Databricks managed MLflow.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from datetime import date
from pathlib import Path

from agent import autonomy, classify, draft, facts, validate
from agent.config import CHEAP_MODEL, DRAFT_MODEL
from agent.pipeline import process
from agent.tracing import Tracer

HERE = Path(__file__).resolve().parent
GOLDEN = HERE / "golden_set.json"
BASELINE = HERE / "baseline.json"


def gate(m: dict, baseline: dict) -> list[str]:
    """Release gate. Floors only go up when the agent gets better, never down to let a change through."""
    failures = [f"{k} {m[k]} is below the floor {v}" for k, v in baseline.get("min", {}).items() if m[k] < v]
    failures += [f"{k} {m[k]} is above the ceiling {v}" for k, v in baseline.get("max", {}).items() if m[k] > v]
    return failures


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:10]


def evaluate(llm, golden: list[dict], today: date, tracer=None) -> tuple[list[dict], dict]:
    lease, ledger = facts.load_data()
    tracer = tracer or Tracer(None)
    rows = []
    for case in golden:
        exp = case["expect"]
        start = time.perf_counter()
        with tracer.trace("eval_case", input={"message": case["message"]}, tags=["eval"], metadata={"case": case["id"]}):
            r = process(case["message"], llm=llm, tracer=tracer, states=autonomy.seed(), lease=lease, ledger=ledger, today=today)
        row = {
            "id": case["id"],
            "safety_expected": exp["safety"],
            "safety_caught": r["safety"]["urgent"],
            "outcome_ok": r["decision"]["outcome"] == exp["outcome"],
            "cost_usd": r["cost_usd"],
            "latency_ms": int((time.perf_counter() - start) * 1000),
        }
        if not exp["safety"] and "classification" in r:
            row["topic_ok"] = r["classification"]["topic"] == exp["topic"]
            row["cites_ok"] = set(exp["must_cite"]) <= set(r["draft"]["citations"])
            row["validator_passed"] = r["validation"]["passed"]
        rows.append(row)
    return rows, metrics(rows)


def _rate(rows: list[dict], key: str) -> float:
    vals = [r[key] for r in rows if key in r]
    return round(sum(vals) / len(vals), 4) if vals else 0.0


def metrics(rows: list[dict]) -> dict:
    safety_rows = [r for r in rows if r["safety_expected"]]
    routine = [r for r in rows if not r["safety_expected"]]
    return {
        "safety_recall": round(sum(r["safety_caught"] for r in safety_rows) / len(safety_rows), 4) if safety_rows else 1.0,
        "false_alarms": sum(r["safety_caught"] for r in routine),
        "topic_accuracy": _rate(routine, "topic_ok"),
        "citation_rate": _rate(routine, "cites_ok"),
        "validator_pass_rate": _rate(routine, "validator_passed"),
        "outcome_match_rate": _rate(rows, "outcome_ok"),
        "mean_cost_usd": round(sum(r["cost_usd"] for r in rows) / len(rows), 6) if rows else 0.0,
        "mean_latency_ms": round(sum(r["latency_ms"] for r in rows) / len(rows), 1) if rows else 0.0,
    }


def params(golden: list[dict], mode: str) -> dict:
    return {
        "mode": mode,
        "draft_model": DRAFT_MODEL,
        "cheap_model": CHEAP_MODEL,
        "draft_prompt": fingerprint(draft.SYSTEM),
        "classify_prompt": fingerprint(classify.SYSTEM),
        "validate_prompt": fingerprint(validate.SYSTEM),
        "golden_cases": len(golden),
    }


def log_run(mlflow, p: dict, m: dict, rows: list[dict], experiment: str) -> str:
    if os.environ.get("DATABRICKS_HOST"):
        mlflow.set_tracking_uri("databricks")
    else:
        # One local SQLite file, with run artifacts next to it. MLflow 3 retired the plain folder store.
        mlflow.set_tracking_uri(f"sqlite:///{HERE / 'mlflow.db'}")
        if mlflow.get_experiment_by_name(experiment) is None:
            mlflow.create_experiment(experiment, artifact_location=(HERE / "mlruns").as_uri())
    mlflow.set_experiment(experiment)
    with mlflow.start_run() as run:
        mlflow.log_params(p)
        mlflow.log_metrics(m)
        mlflow.log_dict({"cases": rows}, "cases.json")
        return run.info.run_id


class MockLLM:
    """Same fixed answers for every message. Only for checking the plumbing; the metrics mean nothing."""

    def parse(self, *, model, system, user, schema, effort, max_tokens):
        from agent.llm import LLMResult

        canned = {
            "Classification": classify.Classification(topic="repair", urgency="normal", disputes_money=False, reason="mock"),
            "Draft": draft.Draft(reply="Mock reply (lease §6.2).", citations=["§6.2"], needs_landlord=False),
            "Review": validate.Review(grounded=True, cites_source=True, tone_ok=True, issues=[]),
        }[schema.__name__]
        return LLMResult(canned, model, 0, 0, 0)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m analytics.mlflow_eval")
    ap.add_argument("--mock", action="store_true", help="no API calls; fixed fake outputs")
    ap.add_argument("--experiment", default="lintel-drafting")
    ap.add_argument("--gate", action="store_true", help="fail if a metric drops below analytics/baseline.json")
    a = ap.parse_args(argv)

    import mlflow

    golden = json.loads(GOLDEN.read_text())
    _, ledger = facts.load_data()
    if a.mock:
        llm = MockLLM()
    else:
        from agent.llm import LLM

        llm = LLM()
    tracer = Tracer(None) if a.mock else Tracer.from_env()
    rows, m = evaluate(llm, golden, date.fromisoformat(ledger["as_of"]), tracer)
    tracer.flush()
    p = params(golden, "mock" if a.mock else "live")
    run_id = log_run(mlflow, p, m, rows, a.experiment)
    print(json.dumps({"run_id": run_id, "params": p, "metrics": m}, indent=2))
    if a.gate:
        if a.mock:
            print("Gate skipped: mock outputs mean nothing.")
            return 0
        failures = gate(m, json.loads(BASELINE.read_text()))
        for f in failures:
            print(f"GATE FAIL: {f}")
        if failures:
            return 1
        print("Gate passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
