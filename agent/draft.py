"""Draft a reply from the lease and ledger facts only, citing where each fact came from."""

from __future__ import annotations

from pydantic import BaseModel, Field

from .config import DRAFT_MODEL


class Draft(BaseModel):
    reply: str = Field(description="The message to the tenant, signed with the landlord's first name.")
    citations: list[str] = Field(description="Every lease clause (like §3.4) or ledger id (like C-2026-12) the reply relies on.")
    needs_landlord: bool = Field(description="True if part of the question can't be answered from the facts.")


SYSTEM = """You draft replies to tenants on behalf of a private landlord, {landlord}.
Rules:
1. Use only the FACTS below. Each fact starts with its sources in square brackets.
2. Copy amounts and dates exactly as written in the facts. Never calculate, round or invent an amount, date or percentage.
3. Put the source of each fact you use in brackets in the reply, like (lease §3.4) or (ledger C-2026-12), and list them in citations.
4. If the facts don't answer the question, or the tenant asks for an exception (waiving a fee, a different date, a lower amount), don't decide it. Say you'll check with {first} and get back to them, and set needs_landlord to true.
5. Warm, short and plain. No legal threats. Two to five sentences.

FACTS
{facts}"""


def draft(llm, masked_message: str, topic: str, sheet, landlord_name: str, model: str = DRAFT_MODEL):
    system = SYSTEM.format(landlord=landlord_name, first=landlord_name.split()[0], facts=sheet.as_text())
    res = llm.parse(model=model, system=system,
                    user=f"Topic: {topic}\nTenant message:\n{masked_message}",
                    schema=Draft, effort="medium", max_tokens=4000)
    return res.parsed, res
