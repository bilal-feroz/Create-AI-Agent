"""Words become suggestions. They are tried out first, and only the writer can make them count."""

import pytest

from app.domain import changes, proposals
from app.domain.errors import Conflict, NotFound
from app.fixtures.canonical import at
from app.persistence.models import CarrierSlot, Demand, Hold, MaterialLot, Offer, Proposal


def proposal_state(demo, proposal):
    return demo.rows(Proposal, Proposal.id == proposal.id)[0].state


def test_a_new_price_is_tried_out_and_leads_to_a_new_offer(demo):
    demo.activate()
    old = demo.offer("P")
    suggestion = demo.write("supplier-a", "P", "We need AED 100 for the panels")
    assert (suggestion.kind, suggestion.works) == ("CHANGE", True)
    assert [(c["label"], c["before"], c["after"]) for c in suggestion.changes] == [
        ("Price for the lot", "AED 80", "AED 100")
    ]
    assert "That works: pickup 19:00 to 19:20, AED 100 for the lot" in demo.last_answer("supplier-a")
    demo.work()
    assert demo.offer("P").id == old.id and demo.offer("P").state == "PENDING_ACCEPTANCES"

    demo.confirm("supplier-a", suggestion)
    new = demo.offer("P")
    assert demo.rows(Offer, Offer.id == old.id)[0].state == "SUPERSEDED"
    assert (new.state, new.landed_cost_fils, new.terms["need"]) == ("PENDING_ACCEPTANCES", 21_000, "A")
    assert new.supersedes_id == old.id and new.attempt == 2
    # Asking for a change is not a failed try, so one more is still possible.
    assert (
        demo.rows(MaterialLot, MaterialLot.code == "P", MaterialLot.operation_id == demo.op_id)[0].offer_attempts
        == 1
    )
    demo.accept_all("P")
    assert demo.offer("P").state == "COMMITTED"


def test_a_late_vehicle_moves_every_trip_it_could_have_made(demo):
    demo.run_to_booked()
    old = demo.offer("P")
    suggestion = demo.write("driver", "P", "The van is 5 minutes late, sorry")
    assert suggestion.works and "load 19:05 to 19:25, deliver 19:45 to 19:55" in demo.last_answer("driver")
    (case,) = demo.open_cases("MESSAGE_NEEDS_ACTION")
    assert "may want to change" in case.summary
    demo.confirm("driver", suggestion)
    assert demo.rows(Offer, Offer.id == old.id)[0].state == "CANCELLED_PRE_PICKUP"
    assert demo.offer("P").pickup_start == at("19:05")
    slots = {s.code: s.loading_start for s in demo.rows(CarrierSlot, CarrierSlot.operation_id == demo.op_id)}
    assert slots["V1-A"] == slots["V1-B"] == at("19:05") and slots["V2-C"] == at("19:25")
    assert demo.open_cases("MESSAGE_NEEDS_ACTION") == []


def test_what_cannot_work_is_said_before_anyone_confirms(demo):
    demo.activate()
    suggestion = demo.write("recipient-a", "P", "We can only receive after 20:00")
    assert suggestion.works is False
    assert "delivery 19:40-19:50 is outside receiving 20:00-20:10" in demo.last_answer("recipient-a")
    demo.confirm("recipient-a", suggestion)
    # Recipient A stays interested, and the lot goes to the next best place.
    assert demo.offer("P").terms["need"] == "B"
    need = demo.rows(Demand, Demand.code == "A", Demand.operation_id == demo.op_id)[0]
    assert (need.state, need.reserved_quantity, need.receive_from) == ("VERIFIED_OPEN", 0, at("20:00"))


def test_other_sides_never_see_the_numbers_behind_a_refusal(demo):
    demo.activate()
    assert demo.write("supplier-a", "P", "We need AED 150 for the panels").works is False
    answer = demo.last_answer("supplier-a")
    assert "more than the buyer" in answer and "210" not in answer and "260" not in answer


def test_the_agent_asks_back_and_remembers_the_question(demo):
    demo.activate()
    assert demo.write("recipient-a", "P", "We can only receive after 20:30") is None
    assert "20:30 instead of 19:35" in demo.last_answer("recipient-a")
    assert "Receive until is still 20:10. What should that be instead?" in demo.last_answer("recipient-a")
    suggestion = demo.write("recipient-a", "P", "until 21:00")
    assert {c["label"]: c["after"] for c in suggestion.changes} == {
        "Receive from": "20:30",
        "Receive until": "21:00",
    }


def test_a_change_that_the_offer_already_meets_needs_nothing(demo):
    demo.activate()
    assert demo.write("recipient-a", "P", "We can only receive after 19:38") is None
    assert "already fits" in demo.last_answer("recipient-a")


def test_written_consent_counts_only_after_confirming_these_terms(demo):
    demo.activate()
    suggestion = demo.write("recipient-a", "P", "We accept")
    assert suggestion.kind == "ACCEPT" and "AED 190" in demo.last_answer("recipient-a")
    for handle in ("supplier-a", "dispatcher"):
        demo.decide(handle, demo.offer("P"))
    demo.work()
    assert demo.offer("P").state == "PENDING_ACCEPTANCES"
    demo.confirm("recipient-a", suggestion)
    assert demo.offer("P").state == "COMMITTED"


def test_a_written_cancellation_recovers_like_the_button(demo):
    demo.run_to_booked()
    suggestion = demo.write("recipient-a", "P", "Our event is off, please cancel")
    demo.confirm("recipient-a", suggestion)
    assert demo.offer("P").terms["need"] == "B" and demo.open_cases("MESSAGE_NEEDS_ACTION") == []


def test_only_the_writer_can_confirm_and_only_once(demo):
    demo.activate()
    suggestion = demo.write("supplier-a", "P", "We need AED 100 for the panels")
    for stranger in ("recipient-a", "dispatcher", "supplier-b", "coordinator"):
        with pytest.raises(NotFound):
            demo.confirm(stranger, suggestion)
    demo.confirm("supplier-a", suggestion)
    offers = len(demo.rows(Offer, Offer.operation_id == demo.op_id))
    demo.confirm("supplier-a", suggestion)
    assert len(demo.rows(Offer, Offer.operation_id == demo.op_id)) == offers


def test_a_newer_message_replaces_the_suggestion_before_it(demo):
    demo.activate()
    first = demo.write("supplier-a", "P", "We need AED 100 for the panels")
    second = demo.write("supplier-a", "P", "We need AED 95 for the panels")
    assert (proposal_state(demo, first), proposal_state(demo, second)) == ("DISMISSED", "OPEN")
    with pytest.raises(Conflict, match="replaced"):
        demo.confirm("supplier-a", first)


def test_not_what_i_meant_changes_nothing_and_closes_the_case(demo):
    demo.run_to_booked()
    suggestion = demo.write("recipient-a", "P", "Can we cancel the coffee order?")
    demo.act("recipient-a", lambda ctx: proposals.dismiss(ctx, ctx.session.get(Proposal, suggestion.id)))
    demo.work()
    assert proposal_state(demo, suggestion) == "DISMISSED" and demo.offer("P").state == "COMMITTED"
    assert demo.open_cases("MESSAGE_NEEDS_ACTION") == []


def test_after_the_handover_starts_words_go_to_a_person(demo):
    demo.run_to_booked()
    demo.clock("19:20")
    demo.pickup("supplier-a", "P")
    assert demo.write("recipient-a", "P", "Please cancel this") is None
    assert "already being handed over" in demo.last_answer("recipient-a")
    assert len(demo.open_cases("MESSAGE_NEEDS_ACTION")) == 1


def test_questions_are_answered_from_the_record_of_their_own_side(demo):
    demo.activate()
    assert demo.write("recipient-a", "P", "When does it arrive?") is None
    assert "19:40 to 19:50 at Workshop A" in demo.last_answer("recipient-a")
    demo.write("supplier-a", "P", "How much do we get, what price?")
    answer = demo.last_answer("supplier-a")
    assert "AED 80 for the whole lot" in answer and "190" not in answer and "110" not in answer


def test_a_vehicle_cannot_be_promised_when_it_is_not_free(demo):
    demo.activate()
    assert demo.write("driver", "P", "We can only load at 20:30") is None
    assert "free from 19:00 to 20:15" in demo.last_answer("driver")


def test_a_failed_change_leaves_everything_as_it_was(demo, monkeypatch):
    """Confirming is one transaction: the offer is not closed if the new facts cannot be stored."""
    demo.activate()
    suggestion = demo.write("driver", "P", "We can only load at 19:05")

    def fail(*_):
        raise RuntimeError("the connection broke")

    monkeypatch.setattr(changes.intake, "change_slot", fail)
    with pytest.raises(RuntimeError):
        demo.confirm("driver", suggestion)
    demo.work()
    assert demo.offer("P").state == "PENDING_ACCEPTANCES" and proposal_state(demo, suggestion) == "OPEN"
    holds = demo.rows(Hold, Hold.operation_id == demo.op_id, Hold.state == "SOFT_ACTIVE")
    assert len(holds) == 3


@pytest.mark.parametrize(
    ("handle", "text", "answer"),
    [
        ("recipient-a", "نقبل العرض", "يبدو أنك توافق على O-1."),
        ("recipient-a", "والله ما نقدر نستلم اليوم، المستودع مقفل", "يبدو أنك لا تريد O-1."),
        ("recipient-a", "ما نقدر نستلم قبل الساعة ٨ ونص", "الاستقبال من 20:30 بدلاً من 19:35"),
        ("supplier-a", "نريد 100 درهم للكمية", "سعر المجموعة 100 درهم بدلاً من 80 درهم"),
        ("recipient-a", "كم السعر؟", "المجموع 190 درهم: 80 درهم للأغراض و110 درهم للنقل."),
        ("driver", "تأخر 5 دقائق", "التحميل 19:05 إلى 19:25، والتوصيل 19:45 إلى 19:55، و110 درهم للرحلة"),
        ("supplier-a", "السلام عليكم", "شكراً. O-1 بانتظار ردّك حتى 18:30."),
        ("supplier-a", "اسألوا سارة", "اكتبه بكلمات أخرى، أو استخدم الأزرار."),
    ],
)
def test_arabic_is_answered_in_arabic(demo, handle, text, answer):
    demo.activate()
    demo.write(handle, "P", text)
    assert answer in demo.last_answer(handle)
    assert "AED" not in demo.last_answer(handle) and " to " not in demo.last_answer(handle)
