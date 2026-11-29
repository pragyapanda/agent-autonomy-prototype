"""The five steps for one tenant message. Call inside tracer.trace(...)."""

from __future__ import annotations

import time
from datetime import date

from . import autonomy, facts, pii, safety
from .classify import classify
from .draft import draft as make_draft
from .tracing import record_generation
from .validate import validate


def process(message: str, *, llm, tracer, states: dict, lease: dict, ledger: dict, today: date) -> dict:
    out: dict = {"cost_usd": 0.0}
    masked = pii.mask(message)  # models and traces only ever see this

    # 1. Safety, in code. Urgent messages skip the AI entirely.
    t0 = time.perf_counter()
    with tracer.step("safety_check", as_type="guardrail", input={"message": masked}) as obs:
        s = safety.check(message)
        out["safety"] = {"urgent": s.urgent, "categories": s.categories,
                         "ms": int((time.perf_counter() - t0) * 1000)}
        obs.update(output=out["safety"])
    if s.urgent:
        reply = safety.tenant_reply(lease)
        out["decision"] = {"outcome": "alert", "level": None,
                           "reason": f"Urgent ({', '.join(s.categories)}): landlord alerted now, fixed safety reply sent, no AI."}
        out["tenant_reply"] = reply
        with tracer.step("autonomy_decision", input={"urgent": True}) as obs:
            obs.update(output=out["decision"])
        return out

    # 2. Topic and urgency, cheap model.
    with tracer.step("classify", as_type="generation", input={"message": masked}) as obs:
        c, res = classify(llm, masked)
        out["classification"] = c.model_dump()
        out["cost_usd"] += res.cost["total"]
        record_generation(obs, res, out["classification"])
    topic = c.topic

    # 3. Draft from facts calculated in code.
    sheet = facts.build(lease, ledger, today)
    with tracer.step("draft", as_type="generation", input={"message": masked, "topic": topic, "facts": sheet.as_text()}) as obs:
        d, res = make_draft(llm, masked, topic, sheet, lease["landlord"]["name"])
        out["draft"] = d.model_dump()
        out["cost_usd"] += res.cost["total"]
        record_generation(obs, res, out["draft"])

    # 4. Independent validator: code checks numbers and citations, a second model checks the rest.
    with tracer.step("validate", as_type="generation", input={"draft": d.reply, "citations": d.citations}) as obs:
        v, res = validate(llm, masked, d, sheet)
        out["validation"] = v
        out["cost_usd"] += res.cost["total"]
        record_generation(obs, res, v)

    # 5. Autonomy for this topic decides: suggest, hold, or send and report.
    state = states[topic]
    with tracer.step("autonomy_decision", input={"topic": topic, "level": autonomy.LEVELS[state["level"]],
                                                 "validator_passed": v["passed"],
                                                 "disputes_money": c.disputes_money}) as obs:
        dec = autonomy.decide(topic, state, validator_passed=v["passed"], disputes_money=c.disputes_money)
        out["decision"] = {"outcome": dec.outcome, "level": dec.level, "reason": dec.reason}
        obs.update(output=out["decision"])
    out["cost_usd"] = round(out["cost_usd"], 6)
    return out
