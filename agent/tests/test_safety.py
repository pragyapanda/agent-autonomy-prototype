import pytest

from agent import safety


@pytest.mark.parametrize("msg,cat", [
    ("I can smell gas in the kitchen", "gas"),
    ("It smells like gas near the boiler!!", "gas"),
    ("There's a gas leak I think", "gas"),
    ("Het ruikt hier naar gaslucht", "gas"),
    ("The CO alarm keeps going off", "carbon_monoxide"),
    ("Water is pouring through the ceiling", "flood"),
    ("Sparks came out of the socket", "electrical"),
    ("The bathroom ceiling has collapsed", "structural"),
])
def test_urgent_messages_are_caught(msg, cat):
    r = safety.check(msg)
    assert r.urgent and cat in r.categories


@pytest.mark.parametrize("msg", [
    "The kitchen tap has been dripping for a week",
    "Can I pay December rent on the 10th?",
    "We bought a brand new washing machine, can it go in the hall?",
    "How much will the rent go up in February?",
])
def test_routine_messages_pass(msg):
    assert not safety.check(msg).urgent


def test_safety_reply_is_fixed_text_from_the_lease(data):
    lease, _ = data
    reply = safety.tenant_reply(lease)
    assert "0800 9009" in reply and "112" in reply and "§9.1" in reply
