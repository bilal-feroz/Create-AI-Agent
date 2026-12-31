"""AT10, AT12, AT14 and AT15: nothing counts as moved or reused until two people say so."""

import pytest

from app.domain import custody, offers, operations, resolution
from app.domain.enums import LotState, OfferState, ShipmentState
from app.domain.errors import Conflict, Forbidden, Invalid, NotFound
from app.fixtures.canonical import at
from app.persistence.models import Evidence, ExceptionCase, Offer, Shipment


@pytest.fixture
def booked(demo):
    demo.run_to_booked()
    return demo


@pytest.fixture
def moving(booked):
    """Lot P is with the carrier."""
    booked.clock("19:20")
    booked.pickup("supplier-a", "P")
    booked.pickup("driver", "P")
    return booked


def test_one_signature_moves_nothing(booked):
    booked.clock("19:20")
    booked.pickup("driver", "P")
    booked.pickup("driver", "P")
    assert booked.shipment("P").state == ShipmentState.READY_FOR_PICKUP
    assert booked.count(Evidence) == 1


@pytest.mark.parametrize(
    ("handle", "changes", "error"),
    [
        ("supplier-a", {"code": "WRONGCDE"}, Conflict),
        ("supplier-a", {"lot_code": "S"}, Conflict),
        ("supplier-a", {"quantity": 7}, Conflict),
        ("supplier-b", {}, NotFound),
        ("recipient-a", {}, Forbidden),
        ("coordinator", {}, Forbidden),
    ],
)
def test_bad_pickup_evidence_is_refused(booked, handle, changes, error):
    booked.clock("19:20")
    with pytest.raises(error):
        booked.pickup(handle, "P", **changes)
    assert booked.count(Evidence) == 0
    assert booked.state_of("P") == LotState.RESERVED


def test_pickup_cannot_be_confirmed_before_loading_ends(booked):
    booked.clock("19:10")
    with pytest.raises(Conflict, match="loading is finished"):
        booked.pickup("supplier-a", "P")


def test_late_pickup_opens_a_case_and_can_be_released(booked):
    booked.clock("19:41")
    with pytest.raises(Conflict, match="Too late"):
        booked.pickup("supplier-a", "P")
    case = booked.open_cases("PICKUP_MISSED")[0]
    booked.act(
        "coordinator",
        lambda ctx: resolution.resolve(ctx, ctx.session.get(ExceptionCase, case.id), "van never came", None),
    )
    booked.work()
    assert booked.shipment("P").state == ShipmentState.CANCELLED_PRE_PICKUP
    assert booked.state_of("P") == LotState.ELIGIBLE_AVAILABLE


def test_cancelling_after_custody_needs_a_person(moving):
    offer = moving.offer("P")
    with pytest.raises(Conflict, match="already being handed over"):
        moving.act("recipient-a", lambda ctx: offers.cancel(ctx, ctx.session.get(Offer, offer.id), "no"))
    moving.work()
    assert len(moving.open_cases("CUSTODY_CONFLICT")) == 1
    assert moving.offer("P").id == offer.id
    assert moving.offer("P").state == OfferState.COMMITTED
    assert moving.demand("A").reserved_quantity == 8


def test_a_completed_delivery_cannot_be_cancelled(moving):
    moving.clock("19:50")
    moving.deliver("driver", "P")
    moving.deliver("recipient-a", "P")
    offer = moving.offer("P")
    with pytest.raises(Conflict, match="already complete"):
        moving.act("recipient-a", lambda ctx: offers.cancel(ctx, ctx.session.get(Offer, offer.id), "no"))


def test_delivery_needs_both_sides(moving):
    moving.clock("19:50")
    moving.deliver("recipient-a", "P")
    assert moving.state_of("P") == LotState.PICKED_UP
    moving.deliver("driver", "P")
    assert moving.state_of("P") == LotState.REUSE_INTENT_VERIFIED


def test_missing_receipt_stays_pending_and_is_chased(moving):
    moving.clock("19:50")
    moving.deliver("driver", "P")
    moving.clock("20:05")
    assert moving.state_of("P") == LotState.DELIVERED_RECEIPT_PENDING
    assert "recipient" in moving.open_cases("RECEIPT_OVERDUE")[0].summary


@pytest.mark.parametrize("problem", [{"quantity": 7}, {"condition": "DAMAGED"}, {"condition": "FAIR"}])
def test_short_or_damaged_deliveries_earn_no_credit(moving, problem):
    moving.clock("19:50")
    moving.deliver("driver", "P")
    moving.deliver("recipient-a", "P", **problem)
    assert moving.state_of("P") == LotState.EXCEPTION
    assert moving.demand("A").fulfilled_quantity == 0
    case = moving.open_cases("RECEIPT_DISPUTE")[0]

    def settle(note, disposition):
        moving.act(
            "coordinator",
            lambda ctx: resolution.resolve(ctx, ctx.session.get(ExceptionCase, case.id), note, disposition),
        )

    with pytest.raises(Invalid, match="what really happened"):
        settle("done", None)
    settle("supplier took them back", "RETURNED_TO_SUPPLIER")
    assert moving.state_of("P") == LotState.EXCEPTION
    assert moving.demand("A").reserved_quantity == 0


@pytest.mark.parametrize(
    "missing", [{"condition": None}, {"intended_use": " "}, {"procurement_reference": "PO-9"}]
)
def test_receipts_need_condition_use_and_the_right_reference(moving, missing):
    moving.clock("19:50")
    with pytest.raises(Invalid):
        moving.deliver("recipient-a", "P", **missing)


def test_installation_is_separate_evidence(moving):
    shipment = moving.shipment("P")

    def install():
        moving.act(
            "recipient-a",
            lambda ctx: custody.attest_installed(ctx, ctx.session.get(Shipment, shipment.id), note="stand 4"),
        )

    with pytest.raises(Conflict, match="Confirm the receipt"):
        install()
    moving.clock("19:50")
    moving.deliver("driver", "P")
    moving.deliver("recipient-a", "P")
    install()
    assert moving.state_of("P") == LotState.REUSE_INSTALLED_VERIFIED


def test_deliveries_in_transit_can_finish_after_the_deadline(moving):
    moving.clock("21:00")
    moving.clock("22:00")
    assert moving.operation().state == "CLEARANCE_CLOSED"
    assert moving.state_of("P") == LotState.PICKED_UP
    with pytest.raises(Conflict):
        moving.pickup("supplier-a", "S")
    moving.deliver("driver", "P")
    moving.deliver("recipient-a", "P")
    assert moving.state_of("P") == LotState.REUSE_INTENT_VERIFIED


def test_closing_records_unplaced_lots_and_waits_for_a_person(booked):
    booked.clock("20:00")
    booked.clock("22:00")
    assert {booked.state_of(x) for x in "PSTC"} == {LotState.UNPLACED_AT_CLOSE}
    assert booked.count(Shipment, Shipment.state == "CANCELLED_PRE_PICKUP") == 3
    with pytest.raises(Conflict, match="still open"):
        booked.act("coordinator", operations.reconcile)
    for case in booked.open_cases():
        booked.act(
            "coordinator",
            lambda ctx, c=case: resolution.resolve(ctx, ctx.session.get(ExceptionCase, c.id), "kept", "STORED"),
        )
    booked.act("coordinator", operations.reconcile)
    assert booked.operation().state == "RECONCILED"


def test_the_clock_only_moves_forward_in_small_steps_and_only_when_simulated(demo):
    with pytest.raises(Invalid, match="forward"):
        demo.clock("18:00")
    with pytest.raises(Invalid, match="two hours"):
        demo.clock("21:00")
    with pytest.raises(Forbidden):
        demo.act("supplier-a", operations.advance_clock, at("18:20"))
    demo.sql("update operation set clock_mode = 'real' where id = :op")
    with pytest.raises(Forbidden, match="synthetic"):
        demo.clock("18:20")
