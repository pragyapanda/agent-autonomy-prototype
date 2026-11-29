"""End to end through the pipeline with a fake model, plus a check that traces are masked."""

from agent import autonomy, pipeline
from agent.classify import Classification
from agent.config import CHEAP_MODEL, DRAFT_MODEL
from agent.draft import Draft
from agent.tracing import Tracer

from .conftest import TODAY, FakeLLM

MSG = "The kitchen tap leaks, water under the sink. Call me on +31 6 1234 5678 or ilse.brandsma@example.com"


def run(llm, states=None, msg=MSG, tracer=None):
    from agent import facts
    lease, ledger = facts.load_data()
    return pipeline.process(msg, llm=llm, tracer=tracer or Tracer(None), states=states or autonomy.seed(),
                            lease=lease, ledger=ledger, today=TODAY)


def test_repair_is_held_for_approval_with_tiered_models():
    llm = FakeLLM()
    r = run(llm)
    assert r["decision"]["outcome"] == "held"
    assert [c["model"] for c in llm.calls] == [CHEAP_MODEL, DRAFT_MODEL, CHEAP_MODEL]
    assert r["validation"]["passed"]
    assert r["cost_usd"] > 0


def test_models_never_see_personal_data():
    llm = FakeLLM()
    run(llm)
    for call in llm.calls:
        assert "1234 5678" not in call["user"] and "example.com" not in call["user"]
        assert "NL91" not in call["system"]


def test_safety_skips_the_models():
    llm = FakeLLM()
    r = run(llm, msg="I smell gas in the hallway")
    assert r["decision"]["outcome"] == "alert" and llm.calls == []


def test_invented_amount_fails_validation_and_is_held_even_at_the_top():
    llm = FakeLLM(
        classification=Classification(topic="late_rent", urgency="normal", disputes_money=False, reason="x"),
        draft=Draft(reply="The late fee is €40.00 (lease §3.4).", citations=["§3.4"], needs_landlord=False),
    )
    r = run(llm, msg="Is there a fine if I pay late?")
    assert not r["validation"]["passed"]
    assert r["decision"]["outcome"] == "held"  # late_rent starts at act and report


def test_late_rent_at_top_level_is_sent():
    llm = FakeLLM(
        classification=Classification(topic="late_rent", urgency="normal", disputes_money=False, reason="x"),
        draft=Draft(reply="December rent of €1,095.00 was due 1 December 2026 (ledger C-2026-12).",
                    citations=["C-2026-12"], needs_landlord=False),
    )
    assert run(llm, msg="Did my rent come in?")["decision"]["outcome"] == "sent"


def test_langfuse_spans_are_nested_and_masked():
    from langfuse import Langfuse
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    from agent import pii

    exporter = InMemorySpanExporter()
    client = Langfuse(public_key="pk-lf-test", secret_key="sk-lf-test", host="http://localhost:1",
                      span_exporter=exporter, mask=lambda *, data, **_: pii.mask_any(data))
    tracer = Tracer(client)
    with tracer.trace("tenant_message", input={"message": MSG}, session_id="L-2024-014") as root:
        run(FakeLLM(), msg=MSG, tracer=tracer)
        root.score_trace(name="validator_pass", value=1, data_type="BOOLEAN")
    client.flush()
    spans = exporter.get_finished_spans()
    names = {s.name for s in spans}
    assert {"tenant_message", "safety_check", "classify", "draft", "validate", "autonomy_decision"} <= names
    root_span = next(s for s in spans if s.name == "tenant_message")
    assert all(s.context.trace_id == root_span.context.trace_id for s in spans)
    dump = " ".join(str(dict(s.attributes)) for s in spans)
    assert "1234 5678" not in dump and "example.com" not in dump and "[PHONE]" in dump
    gen = next(s for s in spans if s.name == "draft")
    assert DRAFT_MODEL in str(dict(gen.attributes))
    client.shutdown()
