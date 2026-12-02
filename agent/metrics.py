"""The numbers a PM would watch, read from the app's own records (not from the tracing tool).

North star: share of drafts the landlord sends unchanged. An edit counts against the agent,
because counting any approval as success would hide exactly the work we're trying to remove.

Around it, four groups:
  quality    how often the validator holds a draft for a person, and how big the edits are
  economics  spend this month against the budget, cost per run, runs on the cheaper model
  safety     mistakes that reached a tenant, and urgent messages caught in code (counter metrics)
  autonomy   which topics have earned the next level
"""

from __future__ import annotations

from . import autonomy


def compute(*, drafts: list[dict], decisions: list[dict], runs: list[dict], audit: list[dict],
            states: dict, spent_usd: float, limit_usd: float) -> dict:
    topic_of = {d["id"]: d["topic"] for d in drafts}
    per_topic: dict[str, dict] = {}
    for dec in decisions:
        t = per_topic.setdefault(topic_of.get(dec["draft_id"], "unknown"),
                                 {"decided": 0, "unchanged": 0, "edited": 0, "rejected": 0, "edit_chars": []})
        t["decided"] += 1
        if dec["decision"] == "approve":
            t["unchanged"] += 1
        elif dec["decision"] == "edit":
            t["edited"] += 1
            if dec.get("edit_distance") is not None:
                t["edit_chars"].append(dec["edit_distance"])
        else:
            t["rejected"] += 1
    for t in per_topic.values():
        t["sent_unchanged"] = round(t["unchanged"] / t["decided"], 4) if t["decided"] else None
        chars = t.pop("edit_chars")
        t["mean_edit_chars"] = round(sum(chars) / len(chars), 1) if chars else None

    decided = sum(t["decided"] for t in per_topic.values())
    unchanged = sum(t["unchanged"] for t in per_topic.values())
    validated = [d for d in drafts if d.get("validator_result")]
    held_by_validator = sum(1 for d in validated if not d["validator_result"].get("passed"))
    ai_runs = [r for r in runs if r["outcome"] != "alert"]

    return {
        "north_star": {"sent_unchanged": round(unchanged / decided, 4) if decided else None, "decided": decided},
        "per_topic": per_topic,
        "quality": {"drafts": len(drafts),
                    "held_by_validator": held_by_validator,
                    "validator_hold_rate": round(held_by_validator / len(validated), 4) if validated else None},
        "economics": {"spent_this_month_usd": spent_usd, "budget_usd": limit_usd,
                      "budget_used": round(spent_usd / limit_usd, 4) if limit_usd else None,
                      "cost_per_ai_run_usd": round(sum(float(r["cost_usd"] or 0) for r in ai_runs) / len(ai_runs), 6) if ai_runs else None,
                      "runs_on_cheap_model": sum(1 for r in runs if r.get("budget_level") == "degrade"),
                      "runs_without_draft": sum(1 for r in runs if r.get("budget_level") == "exhausted")},
        "safety": {"mistakes_reached_tenant": sum(1 for a in audit if a["event"] == "reported_mistake"),
                   "urgent_caught_in_code": sum(1 for r in runs if r["outcome"] == "alert")},
        "autonomy": {t: {"level": autonomy.LEVELS[s["level"]], "ready_to_promote": autonomy.ready_to_promote(t, s)}
                     for t, s in states.items()},
    }


def render(m: dict) -> str:
    pct = lambda v: "n/a" if v is None else f"{v:.0%}"  # noqa: E731
    ns, q, e, s = m["north_star"], m["quality"], m["economics"], m["safety"]
    lines = [f"North star  drafts sent unchanged: {pct(ns['sent_unchanged'])} of {ns['decided']} decided"]
    for topic, t in sorted(m["per_topic"].items()):
        size = f", edits average {t['mean_edit_chars']} chars" if t["mean_edit_chars"] is not None else ""
        lines.append(f"  {topic:14} {pct(t['sent_unchanged'])} unchanged ({t['unchanged']}/{t['decided']}), "
                     f"{t['edited']} edited, {t['rejected']} rejected{size}")
    lines += [
        f"Quality     validator held {q['held_by_validator']} of {q['drafts']} drafts ({pct(q['validator_hold_rate'])})",
        f"Economics   ${e['spent_this_month_usd']:.4f} of ${e['budget_usd']:.2f} this month ({pct(e['budget_used'])}), "
        f"cost per AI run ${(e['cost_per_ai_run_usd'] or 0):.4f}",
        f"            {e['runs_on_cheap_model']} runs on the cheap model, {e['runs_without_draft']} with no draft (budget spent)",
        f"Safety      {s['mistakes_reached_tenant']} mistakes reached a tenant, {s['urgent_caught_in_code']} urgent messages caught in code",
        "Autonomy    " + ", ".join(f"{t} {a['level']}{' (ready)' if a['ready_to_promote'] else ''}"
                                   for t, a in m["autonomy"].items()),
    ]
    return "\n".join(lines)
