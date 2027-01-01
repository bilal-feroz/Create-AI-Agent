"""A reply over HTTP: read once, shown to its writer, confirmed once, and never lost."""

import pytest
from fastapi.testclient import TestClient

from app.agent import reply_reader
from app.agent.extraction import DayUsedUp
from app.agent.reply_reader import ModelChange, ModelReply
from app.api import limits
from app.config import get_settings
from app.worker.runner import Worker
from tests.test_api import Person

PRICE = ModelReply(
    intent="change",
    changes=[ModelChange(field="asking_price_fils", value="10000", quote="a hundred")],
    question_about="other",
)


@pytest.fixture
def sign_in(op_id):
    from app.main import app

    limits.forget()
    client = TestClient(app, raise_server_exceptions=False)
    return lambda handle: Person(client, op_id, handle)


@pytest.fixture
def model(monkeypatch):
    """Stands in for the model. Counts how often it is asked."""
    state = type("Model", (), {"answer": PRICE, "asked": []})

    class Provider:
        name = "live:test-model"

        def ask(self, schema, system, content):
            state.asked.append(content)
            return state.answer

    monkeypatch.setattr(reply_reader, "metered", lambda kind, use, worked: use(Provider()))
    monkeypatch.setattr(get_settings(), "llm_mode", "live")
    return state


def offer_note(person):
    """The first thing the agent wrote to them about lot P."""
    return [m for m in person.snapshot()["messages"] if m["offer"] == "O-1"][-1]["id"]


def suggestion(person):
    return next(m["proposal"] for m in person.snapshot()["messages"] if m["proposal"])


def test_words_become_a_new_offer_after_one_tap(demo, sign_in, model):
    demo.activate()
    supplier = sign_in("supplier-a")
    supplier.post(f"/messages/{offer_note(supplier)}/reply", {"text": "we'd need a hundred for these"})
    made = suggestion(supplier)
    assert (made["kind"], made["state"], made["works"], made["can_confirm"]) == ("CHANGE", "OPEN", True, True)
    assert made["changes"] == [{"label": "Price for the lot", "before": "AED 80", "after": "AED 100"}]
    assert made["reader"] == "live:test-model"
    # The coordinator sees it too, and cannot answer for the supplier.
    boss = sign_in("coordinator")
    assert suggestion(boss)["can_confirm"] is False
    boss.post(f"/proposals/{made['id']}/confirm", status=404)
    sign_in("recipient-a").post(f"/proposals/{made['id']}/confirm", status=404)

    supplier.post(f"/proposals/{made['id']}/confirm")
    demo.work()
    newest = [o for o in supplier.snapshot()["offers"] if o["lot"] == "P"][-1]
    assert (newest["state"], newest["lot_price_fils"]) == ("PENDING_ACCEPTANCES", 10_000)
    events = [e["type"] for e in boss.get(f"/operations/{demo.op_id}/events")]
    wanted = ["REPLY_RECEIVED", "REPLY_UNDERSTOOD", "OFFER_REOPENED", "LOT_CONFIRMED", "OFFER_CREATED"]
    assert [e for e in events if e in wanted][-5:] == wanted


def test_the_model_sees_one_side_only(demo, sign_in, model):
    demo.activate()
    supplier = sign_in("supplier-a")
    supplier.post(f"/messages/{offer_note(supplier)}/reply", {"text": "we'd need a hundred for these"})
    (prompt,) = model.asked
    for secret in ("AED 190", "AED 110", "AED 210", "DEMO-PO", "Recipient", "Supplier A"):
        assert secret not in prompt


def test_sending_twice_is_read_and_stored_once(demo, sign_in, model):
    demo.activate()
    supplier = sign_in("supplier-a")
    path, body = f"/messages/{offer_note(supplier)}/reply", {"text": "a hundred please"}
    first = supplier.post(path, body, **{"idempotency-key": "the-same-reply"})
    again = supplier.post(path, body, **{"idempotency-key": "the-same-reply"})
    assert again == {**first, "repeated": True} and len(model.asked) == 1
    assert len([m for m in supplier.snapshot()["messages"] if m["proposal"]]) == 1


@pytest.mark.parametrize("trouble", ["visitor", "day", "broken"])
def test_people_always_get_an_answer(demo, sign_in, model, monkeypatch, trouble):
    """When the model may not or cannot read, the fixed rules do."""
    demo.activate()
    if trouble == "visitor":
        monkeypatch.setattr(get_settings(), "llm_readings_per_visitor", 0)
    elif trouble == "day":

        def used_up(*_):
            raise DayUsedUp

        monkeypatch.setattr(reply_reader, "metered", used_up)
    else:
        monkeypatch.setattr(reply_reader, "metered", lambda *_: None)
    supplier = sign_in("supplier-a")
    supplier.post(f"/messages/{offer_note(supplier)}/reply", {"text": "We need AED 100 for the lot"})
    assert suggestion(supplier)["reader"] == "fixed rules" and model.asked == []


def test_an_invented_quote_or_field_never_becomes_a_suggestion(demo, sign_in, model):
    demo.activate()
    changes = [
        ModelChange(field="asking_price_fils", value="100", quote="one dirham"),
        ModelChange(field="release_confirmed", value="true", quote="please"),
        ModelChange(field="ready_from", value="soon", quote="please"),
    ]
    model.answer = ModelReply(intent="change", changes=changes, question_about="other")
    supplier = sign_in("supplier-a")
    supplier.post(f"/messages/{offer_note(supplier)}/reply", {"text": "please"})
    assert all(m["proposal"] is None for m in supplier.snapshot()["messages"])


def test_a_confirmed_change_survives_a_restart(with_worker, demo, sign_in, model):
    """The new plan is queued in the same transaction, so another worker finishes it."""
    demo.activate()
    supplier = sign_in("supplier-a")
    supplier.post(f"/messages/{offer_note(supplier)}/reply", {"text": "a hundred please"})
    supplier.post(f"/proposals/{suggestion(supplier)['id']}/confirm")
    assert all(o["state"] != "PENDING_ACCEPTANCES" for o in supplier.snapshot()["offers"] if o["lot"] == "P")
    Worker("after-the-restart").run_until_idle()
    assert [o for o in supplier.snapshot()["offers"] if o["lot"] == "P"][-1]["state"] == "PENDING_ACCEPTANCES"


def test_a_conversation_keeps_its_order(demo, sign_in, model):
    demo.activate()
    supplier = sign_in("supplier-a")
    note = offer_note(supplier)
    for text in ("a hundred please", "sorry, a hundred and no less", "a hundred, final"):
        supplier.post(f"/messages/{note}/reply", {"text": text})
    bodies = [m["body"] for m in supplier.snapshot()["messages"] if m["template"] == "reply"]
    assert bodies == ["a hundred, final", "sorry, a hundred and no less", "a hundred please"]
