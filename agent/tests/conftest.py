"""Shared fakes. No test calls a real model or network service."""

from datetime import date

import pytest

from agent import facts
from agent.classify import Classification
from agent.draft import Draft
from agent.llm import LLMResult
from agent.validate import Review

TODAY = date(2026, 12, 4)


class FakeLLM:
    """Returns canned structured outputs by schema, and records every call."""

    def __init__(self, classification=None, draft=None, review=None):
        self.calls = []
        self.out = {
            Classification: classification or Classification(topic="repair", urgency="normal", disputes_money=False, reason="Leak."),
            Draft: draft or Draft(reply="Hi Ilse, I'll get the plumber to you. I'll respond by 8 December 2026 (lease §6.2).\n\nMarit",
                                  citations=["§6.2"], needs_landlord=False),
            Review: review or Review(grounded=True, cites_source=True, tone_ok=True, issues=[]),
        }

    def parse(self, *, model, system, user, schema, effort, max_tokens):
        self.calls.append({"model": model, "system": system, "user": user, "schema": schema.__name__})
        return LLMResult(self.out[schema], model, 1000, 200, 5)


@pytest.fixture
def data():
    return facts.load_data()


@pytest.fixture
def sheet(data):
    lease, ledger = data
    return facts.build(lease, ledger, TODAY)
