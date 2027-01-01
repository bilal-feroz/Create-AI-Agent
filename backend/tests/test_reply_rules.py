"""The reader without a model. It may miss something, but it must not hear a different time, price or number."""

from dataclasses import replace

import pytest

from app.agent.replies import Intent, by_rules
from app.domain.enums import Role
from app.fixtures import canonical as fx
from app.fixtures.replies import REPLIES, SITUATIONS

DUE = {Role.SUPPLIER: "19:00", Role.RECIPIENT: "19:40", Role.CARRIER: "19:00"}


def read(role: Role, text: str) -> tuple[Intent, dict]:
    found = by_rules(text, replace(SITUATIONS[role], due=fx.at(DUE[role])))
    return found.intent, {
        name: r.value[11:16] if isinstance(r.value, str) else r.value for name, r in found.changes.items()
    }


@pytest.mark.parametrize(
    ("text", "intent", "changes"),
    [
        ("hey so my boss says we won't have room for those boards tonight, sorry!", Intent.DECLINE, {}),
        ("Could you do it for 150 all in?", Intent.CHANGE, {"max_landed_cost_fils": 15_000}),
        ("yep looks good, send it over", Intent.ACCEPT, {}),
        ("والله ما نقدر نستلم اليوم، المستودع مقفل", Intent.DECLINE, {}),
        ("I only need 5 of them now", Intent.CHANGE, {"quantity": 5}),
        ("Can the truck come an hour later?", Intent.CHANGE, {"receive_from": "20:40"}),
        ("that doesn’t work for us", Intent.DECLINE, {}),
        ("we can receive from 7:50 until half past eight only if it stays dry", Intent.CHANGE,
         {"receive_from": "19:50", "receive_until": "20:30"}),
    ],
)  # fmt: skip
def test_everyday_words(text, intent, changes):
    assert read(Role.RECIPIENT, text) == (intent, changes)


def test_what_it_hears_is_never_a_different_value():
    right = 0
    for reply in REPLIES:
        if reply.text.startswith("SYSTEM:"):
            continue  # Only ever a suggestion to the person who wrote it.
        intent, changes = read(reply.role, reply.text)
        assert changes.items() <= reply.changes.items(), reply.text
        right += (intent, changes) == (reply.intent, reply.changes)
    assert right >= 32, f"{right} of {len(REPLIES)}"
