"""Mask personal data before anything leaves for the tracing backend."""

from __future__ import annotations

import re
from typing import Any

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# IBAN: two letters, two check digits, then 11 to 30 letters/digits, optionally in groups of 4.
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}(?:[ ]?[A-Z0-9]{1,3})?\b")
# Phones: +31 6 1234 5678, 06-12345678, (020) 123 4567. A run of digits, spaces, dashes and
# brackets with 9 to 15 digits in it. Dates and euro amounts don't match: too few digits, or a € or comma.
PHONE = re.compile(r"(?<![\w€.,])\+?\(?\d[\d\s()-]{7,}\d(?!\w)")


def _phone(m: re.Match) -> str:
    digits = re.sub(r"\D", "", m.group(0))
    return "[PHONE]" if 9 <= len(digits) <= 15 else m.group(0)


def mask(text: str) -> str:
    text = EMAIL.sub("[EMAIL]", text)
    text = IBAN.sub("[IBAN]", text)  # before phones: IBANs are full of digit groups
    return PHONE.sub(_phone, text)


def mask_any(data: Any) -> Any:
    """Mask strings inside nested dicts and lists. Used as the Langfuse mask function."""
    if isinstance(data, str):
        return mask(data)
    if isinstance(data, dict):
        return {k: mask_any(v) for k, v in data.items()}
    if isinstance(data, (list, tuple)):
        return [mask_any(v) for v in data]
    return data
