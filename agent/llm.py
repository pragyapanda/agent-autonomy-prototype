"""Thin wrapper around the Anthropic SDK: structured output, usage, latency, cost.

Steps call `llm.parse(...)`. Tests pass a fake with the same method.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from .config import DRAFT_MODEL, FALLBACK_BETA, cost_usd


class ModelRefused(Exception):
    pass


@dataclass
class LLMResult:
    parsed: Any
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: int

    @property
    def cost(self) -> dict:
        return cost_usd(self.model, self.input_tokens, self.output_tokens)


class LLM:
    def __init__(self, client=None):
        if client is None:
            import anthropic

            client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
        self.client = client

    def parse(self, *, model: str, system: str, user: str, schema: type, effort: str, max_tokens: int) -> LLMResult:
        kwargs = dict(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_format=schema,
            output_config={"effort": effort},
        )
        start = time.perf_counter()
        if model == DRAFT_MODEL:
            # If the draft model declines, the API reruns the request on a fallback model.
            resp = self.client.beta.messages.parse(**kwargs, betas=[FALLBACK_BETA], fallbacks="default")
        else:
            resp = self.client.messages.parse(**kwargs)
        latency = int((time.perf_counter() - start) * 1000)
        if resp.stop_reason == "refusal":
            raise ModelRefused(f"{model} declined the request")
        if resp.parsed_output is None:
            raise ValueError(f"{model} returned no structured output (stop_reason={resp.stop_reason})")
        return LLMResult(resp.parsed_output, resp.model, resp.usage.input_tokens, resp.usage.output_tokens, latency)
