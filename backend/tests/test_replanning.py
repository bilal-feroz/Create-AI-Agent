"""AT08, AT09, AT11 and AT19: recovering from cancellations without touching anything else."""

import pytest

from app.domain import offers, operations
from app.domain.codes import handover_code
from app.domain.enums import Decision, LotState, OfferState
from app.domain.errors import Conflict, DomainError
from app.persistence.models import CarrierSlot, Offer, PlanRun, Shipment


@pytest.fixture
def booked(demo):
    demo.run_to_booked()
    demo.clock("18:35")
    return demo


def test_old_codes_and_approvals_stop_working_after_replanning(booked):
    old_offer, old_shipment = booked.offer("P"), booked.shipment("P")
    booked.cancel("recipient-a", "P")
    new = booked.offer("P")
    assert new.terms_hash != old_offer.terms_hash
    with pytest.raises(Conflict, match="not the current terms"):
        booked.decide("supplier-a", new, terms_hash=old_offer.terms_hash)
    booked.accept_all("P")
    booked.clock("19:20")
    with pytest.raises(Conflict, match="code is not valid"):
        booked.pickup("supplier-a", "P", code=handover_code(old_shipment.id, "pickup"))
    assert "CODE_REJECTED" in booked.event_types()
    assert booked.state_of("P") == LotState.RESERVED


def test_the_new_plan_explains_why_the_old_buyer_is_out(booked):
    booked.cancel("recipient-a", "P")
    plan = booked.rows(PlanRun)[-1]
    assert plan.trigger.endswith("cancelled by recipient")
    assert plan.objective["mass_g"] == 96_000
    assert plan.warnings == []


def test_a_cancelled_need_does_not_hide_the_measured_reason(booked):
    booked.cancel("recipient-a", "P")
    (case,) = [c for c in booked.open_cases("NO_FEASIBLE_ALTERNATIVE") if "lot C" in c.summary]
    assert "1500" in case.summary
    assert "DIMENSION_OUT_OF_TOLERANCE" in case.reasons


def test_cancelling_twice_is_harmless(booked):
    booked.cancel("recipient-a", "P")
    made = booked.count(Offer)
    old = booked.rows(Offer, Offer.state == OfferState.CANCELLED_PRE_PICKUP)[0]
    booked.act("recipient-a", lambda ctx: offers.cancel(ctx, ctx.session.get(Offer, old.id), "again"))
    booked.work()
    assert booked.count(Offer) == made
    assert booked.demand("A").reserved_quantity == 0


def test_no_buyer_left_is_reported_not_invented(booked):
    booked.cancel("recipient-a", "P")
    booked.decide("recipient-b", booked.offer("P"), Decision.DECLINE, reason="no space")
    booked.work()
    assert booked.state_of("P") == LotState.ELIGIBLE_AVAILABLE
    summaries = [c.summary for c in booked.open_cases("NO_FEASIBLE_ALTERNATIVE")]
    assert any(s.startswith("No safe option for lot P") for s in summaries)
    assert booked.count(Shipment, Shipment.state == "READY_FOR_PICKUP") == 2


def test_a_van_that_breaks_down_is_not_offered_again_for_a_later_run(demo):
    demo.activate()
    demo.decide("dispatcher", demo.offer("P"), Decision.DECLINE, reason="van broke down")
    demo.work()
    assert demo.offer("P").terms["slot"] == "V1-A"
    assert demo.offer("P").state == OfferState.DECLINED
    states = {slot.code: slot.state for slot in demo.rows(CarrierSlot)}
    assert states["V1-A"] == states["V1-B"] == "WITHDRAWN"
    assert states["V2-C"] == states["V3-D"] == "CONFIRMED"


def test_a_supplier_that_declines_must_confirm_again(demo):
    demo.activate()
    demo.decide("supplier-a", demo.offer("P"), Decision.DECLINE, reason="recount needed")
    demo.work()
    assert demo.state_of("P") == LotState.REVIEW_REQUIRED
    assert demo.offer("P").state == OfferState.DECLINED


def test_a_lot_is_offered_at_most_twice_automatically(demo):
    demo.activate()
    demo.clock("18:30")
    demo.clock("18:45")
    demo.clock("18:50")
    assert demo.count(Offer, Offer.lot_id == demo.offer("P").lot_id) == 2
    assert demo.offer("P").state == OfferState.EXPIRED
    assert any("lot P" in c.summary for c in demo.open_cases("NO_FEASIBLE_ALTERNATIVE"))


def test_pause_blocks_new_work_and_keeps_bookings(demo):
    demo.activate()
    demo.accept_all("S", "T")
    demo.accept_all("P", work=False)
    kept = {demo.shipment(x).id for x in "ST"}
    demo.act("coordinator", operations.pause, "gate incident")
    demo.work()
    assert demo.offer("P").state == OfferState.ACCEPTED_ALL
    with pytest.raises(Conflict, match="PAUSED"):
        demo.clock("19:40", work=False)
        demo.pickup("supplier-a", "S")
    assert {demo.shipment(x).id for x in "ST"} == kept


def test_offers_still_expire_while_paused(demo):
    demo.activate()
    demo.act("coordinator", operations.pause, "gate incident")
    demo.clock("18:30")
    assert demo.offer("P").state == OfferState.EXPIRED
    assert demo.count(Offer) == 3
    demo.act("coordinator", operations.activate)
    demo.work()
    assert demo.count(Offer) == 6


def test_resuming_books_what_was_already_agreed(demo):
    demo.activate()
    demo.accept_all("P", work=False)
    demo.act("coordinator", operations.pause, "short stop")
    demo.work()
    demo.act("coordinator", operations.activate)
    demo.work()
    assert demo.offer("P").state == OfferState.COMMITTED


def test_stale_plans_are_thrown_away(demo):
    from app.agent import planning
    from app.domain.context import lock_operation
    from app.domain.enums import ActorKind
    from app.persistence.db import unit_of_work

    demo.act("coordinator", operations.activate)
    with unit_of_work() as s:
        planned = planning.compute(s, demo.op_id)
    demo.act("coordinator", operations.change_policy, {"operation_budget_fils": 1_000})
    with pytest.raises(planning.StalePlan), unit_of_work() as s:
        planning.apply(lock_operation(s, demo.op_id, kind=ActorKind.AGENT), planned, "late")
    assert demo.count(Offer) == 0


def test_a_party_cannot_cancel_someone_elses_offer(booked):
    offer = booked.offer("P")
    with pytest.raises(DomainError):
        booked.act("recipient-c", lambda ctx: offers.cancel(ctx, ctx.session.get(Offer, offer.id), "x"))
