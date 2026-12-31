"""AT05, AT06 and AT07: holds, exact approvals and the last check before booking."""

import pytest

from app.domain import operations
from app.domain.enums import Decision, LotState, OfferState
from app.domain.errors import Conflict, DomainError, Forbidden, NotFound
from app.persistence.models import Acceptance, Hold, Message, Offer, OutboxTask, Shipment


@pytest.fixture
def offered(demo):
    demo.activate()
    return demo


def test_offers_hold_resources_message_everyone_and_expire(offered):
    offer = offered.offer("P")
    assert offered.state_of("P") == LotState.HELD
    assert offered.count(Hold, Hold.offer_id == offer.id, Hold.state == "SOFT_ACTIVE") == 1
    templates = {m.template for m in offered.rows(Message, Message.offer_id == offer.id)}
    assert templates == {"offer_supplier", "offer_recipient", "offer_carrier"}
    timer = offered.rows(OutboxTask, OutboxTask.entity_id == offer.id, OutboxTask.type == "EXPIRE_OFFER")
    assert [t.due_at for t in timer] == [offer.expires_at]


def test_one_or_two_approvals_book_nothing(offered):
    offer = offered.offer("P")
    offered.decide("recipient-a", offer)
    offered.decide("supplier-a", offer)
    offered.work()
    assert offered.offer("P").state == OfferState.PENDING_ACCEPTANCES
    assert offered.count(Shipment) == 0
    offered.decide("dispatcher", offer)
    offered.work()
    assert offered.offer("P").state == OfferState.COMMITTED
    assert offered.count(Shipment) == 1


def test_accepting_twice_changes_nothing(offered):
    offer = offered.offer("P")
    for _ in range(2):
        offered.decide("recipient-a", offer)
    assert offered.event_types().count("OFFER_ACCEPTED") == 1
    with pytest.raises(Conflict, match="already answered"):
        offered.decide("recipient-a", offer, Decision.DECLINE)


@pytest.mark.parametrize(
    ("handle", "error"),
    [
        ("recipient-b", NotFound),  # another buyer
        ("supplier-b", NotFound),  # another supplier
        ("coordinator", Forbidden),  # runs the venue but cannot consent for others
        ("reviewer", Conflict),  # nothing to review below the limit
    ],
)
def test_only_the_named_parties_can_answer(offered, handle, error):
    with pytest.raises(error):
        offered.decide(handle, offered.offer("P"))


def test_approval_must_match_the_exact_terms(offered):
    with pytest.raises(Conflict, match="not the current terms"):
        offered.decide("recipient-a", offered.offer("P"), terms_hash="0" * 64)


def test_costs_above_the_limit_need_a_reviewer(demo):
    demo.act("coordinator", operations.change_policy, {"auto_authority_fils": 15_000})
    demo.activate()
    offer = demo.offer("P")
    assert offer.needs_review and len(demo.open_cases("COST_REVIEW")) == 1
    demo.accept_all("P")
    assert demo.offer("P").state == OfferState.PENDING_ACCEPTANCES
    demo.decide("reviewer", offer)
    demo.work()
    assert demo.offer("P").state == OfferState.COMMITTED
    assert not demo.open_cases("COST_REVIEW")


def test_a_reviewer_refusal_releases_the_hold(demo):
    demo.act("coordinator", operations.change_policy, {"auto_authority_fils": 15_000})
    demo.activate()
    offer = demo.offer("P")
    demo.decide("reviewer", offer, Decision.DECLINE, reason="too expensive")
    assert demo.demand("A").reserved_quantity == 0
    demo.work()
    # The refused pair is not offered again. The agent tries the other buyer.
    assert demo.offer("P").terms["need"] == "B"


BREAKAGES = {
    "slot withdrawn": "update carrier_slot set state = 'WITHDRAWN' where operation_id = :op and code = 'V1-A'",
    "quote expired": "update carrier_slot set quote_expires_at = '2027-01-20 18:10+04' "
    "where operation_id = :op and code = 'V1-A'",
    "vehicle too small": "update carrier_slot set max_weight_g = 1000 where operation_id = :op and code = 'V1-A'",
    "budget cut": "update operation_policy set operation_budget_fils = 100 where operation_id = :op",
    "need changed": "update demand set max_landed_cost_fils = 100 where operation_id = :op and code = 'A'",
    "need cancelled": "update demand set state = 'CANCELLED' where operation_id = :op and code = 'A'",
    "gate closed": "update gate set closes_at = '2027-01-20 18:50+04' where operation_id = :op",
    "price changed": "update material_lot set asking_price_fils = 8001 where operation_id = :op and code = 'P'",
    "deadline moved": "update operation set clearance_deadline = '2027-01-20 19:20+04' where id = :op",
}


@pytest.mark.parametrize("change", BREAKAGES.values(), ids=BREAKAGES.keys())
def test_booking_rechecks_everything_after_the_last_approval(offered, change):
    offered.accept_all("P", work=False)
    first = offered.offer("P")
    assert first.state == OfferState.ACCEPTED_ALL
    offered.sql(change)
    offered.work()
    closed = offered.rows(Offer, Offer.id == first.id)[0]
    assert closed.state == OfferState.SUPERSEDED
    assert offered.count(Shipment, Shipment.offer_id == first.id) == 0
    need = offered.demand("A")
    held = offered.rows(Hold, Hold.demand_id == need.id, Hold.state == "SOFT_ACTIVE")
    assert need.reserved_quantity == sum(h.quantity for h in held)
    assert offered.count(OutboxTask, OutboxTask.attempts > 1) == 0
    assert "COMMIT_BLOCKED" in offered.event_types()


def test_half_approved_offer_expires_and_a_late_approval_is_refused(offered):
    offer = offered.offer("P")
    offered.decide("recipient-a", offer)
    offered.decide("supplier-a", offer)
    offered.clock("18:30", work=False)
    with pytest.raises(Conflict, match="expired"):
        offered.decide("dispatcher", offer)
    offered.work()
    assert offered.rows(Offer, Offer.id == offer.id)[0].state == OfferState.EXPIRED
    assert offered.event_types().count("OFFER_EXPIRED") == 3
    second = offered.offer("P")
    assert second.id != offer.id
    with pytest.raises(DomainError):
        offered.decide("dispatcher", offer)


def test_reminders_go_only_to_people_who_have_not_answered(offered):
    offer = offered.offer("P")
    offered.decide("recipient-a", offer)
    offered.clock("18:26")
    reminders = offered.rows(Message, Message.offer_id == offer.id, Message.template == "reminder")
    waiting = {offered.actor("supplier-a").org_id, offered.actor("dispatcher").org_id}
    assert {m.target_org_id for m in reminders} == waiting


def test_acceptances_record_who_agreed_to_what(offered):
    offered.accept_all("P")
    offer = offered.offer("P")
    from app.persistence.db import unit_of_work

    with unit_of_work() as s:
        rows = s.query(Acceptance).filter_by(offer_id=offer.id).all()
    assert {r.role for r in rows} == {"supplier", "recipient", "carrier"}
    assert {r.terms_hash for r in rows} == {offer.terms_hash}
    assert next(r for r in rows if r.role == "recipient").amount_fils == 19_000
