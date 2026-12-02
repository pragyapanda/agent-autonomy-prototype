"""Command line: python -m agent.run "tenant message"

Other commands:
  python -m agent.run --status            show each topic's level and track record
  python -m agent.run --promote repair    promote a topic that has cleared every bar
  python -m agent.run --report-mistake late_rent
  python -m agent.run --metrics           the numbers a PM watches: drafts sent unchanged, quality, spend, safety
  python -m agent.run --reset             back to the starting track records (local JSON only)
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date

from . import autonomy, budget, facts, metrics
from .config import STATE_FILE
from .store import Repository
from .tracing import Tracer

LINE = "─" * 64


def show_status(states: dict) -> None:
    for topic, s in states.items():
        cap = autonomy.ceiling(topic)
        ready = "  READY TO PROMOTE" if autonomy.ready_to_promote(topic, s) else ""
        print(f"{topic:14} {autonomy.LEVELS[s['level']]:18} {s['decisions']:3} decisions, "
              f"{autonomy.approval_rate(s):.1%} approved as drafted, {autonomy.overrides(s)} overrides, "
              f"{s['errors']} errors (ceiling: {autonomy.LEVELS[cap]}){ready}")


def ask(prompt: str, options: str) -> str:
    while True:
        ans = input(prompt).strip().lower()[:1]
        if ans in options:
            return ans


def landlord_step(result: dict, tracer, root, repo: Repository, ids: dict, states: dict) -> None:
    topic = result["classification"]["topic"]
    outcome = result["decision"]["outcome"]
    draft = result["draft"]["reply"]
    if outcome == "sent":
        print("\nSent to the tenant and reported in your summary.")
        if ask("Report it as a mistake? [y/N] ", "yn\n") == "y":
            new = autonomy.report_mistake(states[topic])
            repo.save_autonomy(states)
            repo.audit("landlord", "reported_mistake", topic)
            repo.audit("system", "demoted", topic, {"to": autonomy.LEVELS[new]})
            root.score_trace(name="landlord_decision", value="mistake", data_type="CATEGORICAL")
            print(f"Counted as an error. {topic} dropped to {autonomy.LEVELS[new]}.")
        return

    choice = ask("\n[a]pprove as drafted, [e]dit, or [r]eject? ", "aer")
    decision = {"a": "approve", "e": "edit", "r": "reject"}[choice]
    final, dist = (draft, 0) if decision == "approve" else (None, None)
    if decision == "edit":
        print("Type your version, end with an empty line:")
        lines = []
        while (line := input()) != "":
            lines.append(line)
        final = "\n".join(lines) or draft
        dist = autonomy.edit_distance(draft, final)
    with tracer.step("landlord_decision", input={"outcome": outcome}) as obs:
        obs.update(output={"decision": decision, "edit_distance": dist, "final": final})
    root.score_trace(name="landlord_decision", value=decision, data_type="CATEGORICAL")
    if dist is not None:
        root.score_trace(name="edit_distance", value=dist, data_type="NUMERIC")
    autonomy.record(states[topic], decision)
    repo.save_autonomy(states)
    if ids.get("draft_id"):
        repo.save_decision(ids["draft_id"], decision, final, dist)
    repo.audit("landlord", decision, topic, {"edit_distance": dist})
    print({"approve": "Approved and sent. Counted toward the record.",
           "edit": f"Sent your version. Counted as an override (edit distance {dist}).",
           "reject": "Rejected, nothing sent. Counted as an override."}[decision])
    if autonomy.ready_to_promote(topic, states[topic]):
        print(f"{topic} has cleared every bar. Promote it with: python -m agent.run --promote {topic}")


def handle_message(message: str, today: date) -> int:
    from .llm import LLM
    from .pipeline import process

    lease, ledger = facts.load_data()
    repo = Repository.from_env(STATE_FILE)
    states = repo.load_autonomy()
    tracer = Tracer.from_env()
    spent, limit = repo.month_spend(), budget.monthly_limit()
    level = budget.level(spent, limit)
    print(f"Tracing: {'Langfuse' if tracer.enabled else 'off (no LANGFUSE keys set), running without it'}")
    print(f"Storage: {repo.db.name}")
    print(f"Budget:  ${spent:.4f} of ${limit:.2f} this month, {level}")
    print(LINE)

    with tracer.trace("tenant_message", input={"message": message}, session_id=lease["lease_id"],
                      tags=["cli"], metadata={"as_of": today.isoformat()}) as root:
        result = process(message, llm=LLM(), tracer=tracer, states=states, lease=lease, ledger=ledger, today=today,
                         budget_level=level)
        print_result(result)
        root.update(output={"decision": result["decision"], "reply": result.get("tenant_reply") or result.get("draft", {}).get("reply")})
        if "validation" in result:
            root.score_trace(name="validator_pass", value=1 if result["validation"]["passed"] else 0, data_type="BOOLEAN")
        ids = repo.save_run(tenant_message=message, result=result, trace_id=tracer.trace_id)
        repo.save_agent_run(result, tracer.trace_id)
        if result["decision"]["outcome"] == "alert":
            repo.audit("system", "safety_alert", None, {"categories": result["safety"]["categories"]})
        elif "draft" not in result:
            repo.audit("system", "budget_spent", result["classification"]["topic"], {"spent_usd": spent, "limit_usd": limit})
        else:
            repo.audit("agent", f"draft_{result['decision']['outcome']}", result["classification"]["topic"])
            landlord_step(result, tracer, root, repo, ids, states)
    tracer.flush()
    if tracer.url():
        print(f"\nTrace: {tracer.url()}")
    return 0


def print_result(r: dict) -> None:
    s = r["safety"]
    print(f"1 safety_check      {'URGENT ' + ', '.join(s['categories']) if s['urgent'] else 'clear'}  (code, {s['ms']} ms)")
    if s["urgent"]:
        print(f"5 autonomy_decision ALERT. {r['decision']['reason']}")
        print(LINE)
        print("!! LANDLORD ALERTED NOW (in production: call and SMS)")
        print(f"Reply sent to tenant (fixed text, not AI):\n{r['tenant_reply']}")
        return
    c, dec = r["classification"], r["decision"]
    print(f"2 classify          {c['topic']}, urgency {c['urgency']}, disputes money: {c['disputes_money']}")
    if "draft" not in r:
        print(f"5 autonomy_decision HELD. {dec['reason']}")
        print(f"  model cost        ${r['cost_usd']:.4f}")
        print(LINE)
        return
    d, v = r["draft"], r["validation"]
    if r["budget"]["level"] == budget.DEGRADE:
        print(f"  budget            past {budget.DEGRADE_AT:.0%}: drafted on the cheaper model ({r['budget']['draft_model']})")
    print(f"3 draft             cites {', '.join(d['citations']) or 'nothing'}; hands over to landlord: {d['needs_landlord']}")
    flags = v["code_issues"] + v["model_issues"]
    print(f"4 validate          {'PASS' if v['passed'] else 'FAIL'}" + (f": {'; '.join(flags)}" if flags else ""))
    print(f"5 autonomy_decision {dec['outcome'].upper()} at {autonomy.LEVELS[dec['level']]}. {dec['reason']}")
    print(f"  model cost        ${r['cost_usd']:.4f}")
    if d["needs_landlord"]:
        print("  needs you         the tenant asked something only you can decide")
    print(LINE)
    print(d["reply"])
    print(LINE)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m agent.run", description="Lintel agent: one tenant message through the pipeline.")
    p.add_argument("message", nargs="?", help="the tenant's message")
    p.add_argument("--today", help="date to calculate from (default: the sample ledger's as_of date)")
    p.add_argument("--status", action="store_true")
    p.add_argument("--promote", metavar="TOPIC")
    p.add_argument("--report-mistake", metavar="TOPIC")
    p.add_argument("--reset", action="store_true")
    p.add_argument("--metrics", action="store_true")
    a = p.parse_args(argv)

    if a.reset:
        if STATE_FILE.exists():
            STATE_FILE.unlink()
        print("Local state reset to the starting track records.")
        return 0
    repo = Repository.from_env(STATE_FILE)
    if a.metrics:
        m = metrics.compute(drafts=repo.rows("drafts"), decisions=repo.rows("landlord_decisions"),
                            runs=repo.rows("run_costs"), audit=repo.rows("audit_log"),
                            states=repo.load_autonomy(), spent_usd=repo.month_spend(), limit_usd=budget.monthly_limit())
        print(metrics.render(m))
        return 0
    if a.status or a.promote or a.report_mistake:
        states = repo.load_autonomy()
        topic = a.promote or a.report_mistake
        if topic and topic not in states:
            print(f"Unknown topic {topic}. Topics: {', '.join(states)}")
            return 2
        if a.promote:
            try:
                new = autonomy.promote(topic, states[topic])
            except ValueError as e:
                print(e)
                return 1
            repo.save_autonomy(states)
            repo.audit("landlord", "promoted", topic, {"to": autonomy.LEVELS[new]})
            print(f"{topic} promoted to {autonomy.LEVELS[new]}.")
        if a.report_mistake:
            new = autonomy.report_mistake(states[topic])
            repo.save_autonomy(states)
            repo.audit("landlord", "reported_mistake", topic)
            print(f"Counted as an error. {topic} dropped to {autonomy.LEVELS[new]}.")
        show_status(states)
        return 0
    if not a.message:
        p.print_help()
        return 2

    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        print("No ANTHROPIC_API_KEY found. Copy .env.example to .env and add your key.")
        return 1
    _, ledger = facts.load_data()
    today = date.fromisoformat(a.today or ledger["as_of"])
    import anthropic

    try:
        return handle_message(a.message, today)
    except anthropic.AuthenticationError:
        print("The Anthropic API rejected the key. Check ANTHROPIC_API_KEY in .env.")
    except anthropic.RateLimitError:
        print("Rate limited by the Anthropic API. Wait a minute and try again.")
    except anthropic.APIStatusError as e:
        print(f"Anthropic API error {e.status_code}: {e.message}")
    except anthropic.APIConnectionError:
        print("Couldn't reach the Anthropic API. Check your connection.")
    except anthropic.AnthropicError as e:  # e.g. no credentials found
        print(f"Anthropic client error: {e}. Set ANTHROPIC_API_KEY in .env.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
