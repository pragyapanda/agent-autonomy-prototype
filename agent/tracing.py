"""Langfuse tracing, optional. One trace per tenant message, one span per step.

Everything sent is masked twice: steps pass masked text, and the client's
mask function runs pii.mask_any over every input, output and metadata field.
Without keys the same calls go to a no op, so the pipeline code doesn't change.
"""

from __future__ import annotations

import os
from contextlib import contextmanager

from . import pii


class _NoOp:
    id = None
    trace_id = None

    def update(self, **_):
        return self

    def score(self, **_):
        pass

    def score_trace(self, **_):
        pass


class Tracer:
    def __init__(self, client=None):
        self.client = client
        self.enabled = client is not None
        self.trace_id = None

    @classmethod
    def from_env(cls) -> "Tracer":
        if not (os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY")):
            return cls(None)
        from langfuse import Langfuse

        client = Langfuse(
            host=os.environ.get("LANGFUSE_HOST", "https://cloud.langfuse.com"),
            mask=lambda *, data, **_: pii.mask_any(data),
        )
        return cls(client)

    @contextmanager
    def trace(self, name: str, *, input, session_id: str | None = None, tags: list[str] | None = None, metadata=None):
        if not self.enabled:
            yield _NoOp()
            return
        from langfuse import propagate_attributes

        with self.client.start_as_current_observation(as_type="agent", name=name, input=pii.mask_any(input),
                                                      metadata=metadata) as root:
            with propagate_attributes(trace_name=name, session_id=session_id, tags=tags or []):
                self.trace_id = root.trace_id
                yield root

    @contextmanager
    def step(self, name: str, *, as_type: str = "span", input=None, **kw):
        """as_type 'generation' for model calls (model, usage_details, cost_details go in update)."""
        if not self.enabled:
            yield _NoOp()
            return
        with self.client.start_as_current_observation(as_type=as_type, name=name, input=pii.mask_any(input), **kw) as obs:
            yield obs

    def url(self) -> str | None:
        if not self.enabled or not self.trace_id:
            return None
        try:
            return self.client.get_trace_url(trace_id=self.trace_id)
        except Exception:
            return None

    def flush(self) -> None:
        if self.enabled:
            self.client.flush()


def record_generation(obs, res, output) -> None:
    """Attach model, tokens, cost and masked output to a generation span."""
    obs.update(
        model=res.model,
        output=pii.mask_any(output),
        usage_details={"input": res.input_tokens, "output": res.output_tokens},
        cost_details=res.cost,
        metadata={"latency_ms": res.latency_ms},
    )
