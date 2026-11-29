"""Models, prices and paths. Everything tunable lives here."""

from __future__ import annotations

import os
from pathlib import Path

try:  # .env is optional; plain environment variables work too
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
STATE_FILE = Path(os.environ.get("LINTEL_STATE_FILE", ROOT / "state.json"))

# Tiered by cost of error: the reply a tenant reads gets the stronger model,
# routine sorting and checking get the cheap one.
DRAFT_MODEL = "claude-sonnet-5-5"
CHEAP_MODEL = "claude-haiku-5-5"  # classify + validate

# Server side fallback if the draft model declines a request (see README).
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# USD per million tokens (input, output). Used for the cost shown in traces.
PRICES = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> dict:
    p_in, p_out = PRICES.get(model, (0.0, 0.0))
    c_in = input_tokens * p_in / 1_000_000
    c_out = output_tokens * p_out / 1_000_000
    return {"input": round(c_in, 6), "output": round(c_out, 6), "total": round(c_in + c_out, 6)}
