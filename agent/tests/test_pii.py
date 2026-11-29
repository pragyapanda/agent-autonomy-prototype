from agent import pii


def test_masks_email_phone_iban():
    text = ("Mail me at ilse.brandsma@example.com or call +31 6 1234 5678 or 06-12345678. "
            "My IBAN is NL91 ABNA 0417 1643 00 (also NL91ABNA0417164300).")
    out = pii.mask(text)
    assert "example.com" not in out and "1234" not in out and "ABNA" not in out
    assert out.count("[EMAIL]") == 1 and out.count("[PHONE]") == 2 and out.count("[IBAN]") == 2


def test_keeps_amounts_dates_and_ids():
    text = "Rent €1,095.00 was due 1 December 2026 (ledger C-2026-12, lease §3.4), paid 2024-01-20, 3 days late."
    assert pii.mask(text) == text


def test_mask_any_walks_nested_data():
    data = {"input": {"message": "call 0612345678"}, "list": ["a@b.nl", 5], "n": 3}
    assert pii.mask_any(data) == {"input": {"message": "call [PHONE]"}, "list": ["[EMAIL]", 5], "n": 3}
