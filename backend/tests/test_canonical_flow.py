"""AT03, AT08 and AT15: the whole demo story, driven by people and the real worker."""

from app.domain.enums import LotState, OfferState
from app.fixtures.canonical import at
from app.persistence.db import unit_of_work
from app.persistence.models import DomainEvent, Hold, Offer, PlanRun, Shipment
from sqlalchemy import select

from tests.driver import active_mass


def test_plan_book_cancel_recover_and_receive(demo):
    demo.activate()
    plan = demo.rows(PlanRun)[-1]
    assert plan.objective["mass_g"] == 156_000 and plan.objective["cost_fils"] == 43_000
    assert active_mass(demo, "SOFT_ACTIVE") == 156_000
    assert demo.count(Shipment) == 0
    first = demo.offer("P")
    assert first.terms["need"] == "A" and first.expires_at == at("18:30")

    demo.accept_all("P", "S", "T")
    assert active_mass(demo, "COMMITTED_ACTIVE") == 156_000
    assert demo.count(Shipment) == 3
    kept = {lot: demo.shipment(lot).id for lot in "ST"}

    demo.clock("18:35")
    demo.cancel("recipient-a", "P")
    second = demo.offer("P")
    assert second.terms["need"] == "B" and second.terms["slot"] == "V1-B"
    assert (second.landed_cost_fils, second.expires_at) == (21_500, at("18:50"))
    assert second.landed_cost_fils - first.landed_cost_fils == 2_500
    assert second.supersedes_id == first.id
    assert active_mass(demo, "SOFT_ACTIVE") == 96_000
    assert active_mass(demo, "COMMITTED_ACTIVE") == 60_000
    assert {lot: demo.shipment(lot).id for lot in "ST"} == kept

    demo.accept_all("P")
    committed = demo.rows(Hold, Hold.state == "COMMITTED_ACTIVE")
    assert sum(h.cost_fils for h in committed) == 45_500

    for time, lot in (("19:20", "P"), ("19:40", "S"), ("20:00", "T")):
        demo.clock(time)
        demo.pickup(demo.parties(demo.offer(lot))[0], lot)
        assert demo.state_of(lot) == LotState.RESERVED
        demo.pickup("driver", lot)
        assert demo.state_of(lot) == LotState.PICKED_UP
    assert not any(demo.state_of(x) == LotState.REUSE_INTENT_VERIFIED for x in "PST")

    demo.clock("20:05")
    for lot, recipient in (("P", "recipient-b"), ("S", "recipient-c")):
        demo.deliver("driver", lot)
        demo.deliver(recipient, lot)
    demo.clock("20:25")
    demo.deliver("driver", "T")
    demo.deliver("recipient-d", "T")
    assert [demo.state_of(x) for x in "PST"] == [LotState.REUSE_INTENT_VERIFIED] * 3
    assert demo.demand("B").fulfilled_quantity == 8 and demo.demand("B").reserved_quantity == 0
    assert demo.demand("A").state == "CANCELLED"

    demo.clock("22:00")
    assert demo.operation().state == "CLEARANCE_CLOSED"
    assert demo.state_of("C") == LotState.UNPLACED_AT_CLOSE
    assert demo.state_of("X") == LotState.EXCLUDED
    assert demo.count(Offer, Offer.state == OfferState.COMPLETED) == 3
    assert demo.count(Offer, Offer.state == OfferState.CANCELLED_PRE_PICKUP) == 1


def test_history_is_gapless_and_links_cancellation_to_the_new_offer(demo):
    demo.run_to_booked()
    demo.clock("18:35")
    demo.cancel("recipient-a", "P")
    with unit_of_work() as s:
        events = s.scalars(
            select(DomainEvent).where(DomainEvent.operation_id == demo.op_id).order_by(DomainEvent.seq)
        ).all()
    assert [e.seq for e in events] == list(range(1, len(events) + 1))
    by_id = {e.id: e for e in events}
    event = next(e for e in reversed(events) if e.type == "OFFER_CREATED")
    trail = [event.type]
    while event.causation_id:
        event = by_id[event.causation_id]
        trail.append(event.type)
    assert trail[:3] == ["OFFER_CREATED", "PLAN_COMPUTED", "OFFER_CANCELLED"]
