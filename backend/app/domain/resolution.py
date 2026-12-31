"""What a person can do with an open case. No resolution can mark a lot as reused."""

import uuid

from sqlalchemy import select

from app.domain import cases
from app.domain.context import Ctx
from app.domain.enums import (
    CaseState,
    CaseType,
    EvidenceStep,
    HoldState,
    LotState,
    OfferState,
    OperationState,
    Role,
    ShipmentState,
)
from app.domain.errors import Conflict, Forbidden, Invalid
from app.domain.offers import parts, release
from app.domain.transitions import move
from app.persistence.models import Evidence, ExceptionCase, MaterialLot, Offer, Shipment

DISPOSITIONS = {
    "RETURNED_TO_SUPPLIER": "Returned to the supplier",
    "STORED": "Put into storage",
    "SENT_TO_RECYCLING": "Sent to recycling",
    "DISPOSED": "Disposed of as waste",
    "OTHER": "Other",
}
NEEDS_DISPOSITION = (CaseType.NO_FEASIBLE_ALTERNATIVE, CaseType.RECEIPT_DISPUTE)


def resolve(ctx: Ctx, case: ExceptionCase, note: str, disposition: str | None) -> ExceptionCase:
    actor = ctx.require_role(Role.COORDINATOR, Role.REVIEWER)
    if case.state != CaseState.OPEN:
        return case
    if case.type == CaseType.COST_REVIEW:
        raise Conflict("USE_REVIEW", "Approve or refuse the offer itself")
    if case.assigned_role == Role.COORDINATOR and actor.role != Role.COORDINATOR:
        raise Forbidden("ROLE_NOT_ALLOWED", "This case belongs to the coordinator")
    if disposition is not None and disposition not in DISPOSITIONS:
        raise Invalid("UNKNOWN_DISPOSITION", "Pick one of the listed outcomes", options=list(DISPOSITIONS))
    if case.type in NEEDS_DISPOSITION and disposition is None:
        raise Invalid("DISPOSITION_REQUIRED", "Say what really happened to the lot")

    if case.type == CaseType.NO_FEASIBLE_ALTERNATIVE:
        ctx.session.get(MaterialLot, case.entity_id).disposition = f"{DISPOSITIONS[disposition]}: {note}"
    elif case.type == CaseType.RECEIPT_DISPUTE:
        _settle_dispute(ctx, case.entity_id, f"{DISPOSITIONS[disposition]}: {note}")
    elif case.type == CaseType.PICKUP_MISSED:
        _free_missed_pickup(ctx, case.entity_id)
    elif case.type == CaseType.CUSTODY_CONFLICT:
        _settle_half_pickup(ctx, case.entity_id, disposition, note)
    cases.close_case(ctx, case, note)
    return case


def _settle_dispute(ctx: Ctx, shipment_id: uuid.UUID, outcome: str) -> None:
    offer = ctx.session.get(Offer, ctx.session.get(Shipment, shipment_id).offer_id)
    lot, demand, _, hold = parts(ctx, offer)
    move(hold, HoldState.RELEASED_ON_COMPLETION)
    hold.released_at = ctx.now
    demand.reserved_quantity -= hold.quantity
    lot.disposition = outcome
    ctx.request_replan("A disputed delivery was settled")


def _free_missed_pickup(ctx: Ctx, shipment_id: uuid.UUID) -> None:
    shipment = ctx.session.get(Shipment, shipment_id)
    if shipment.state != ShipmentState.READY_FOR_PICKUP:
        return
    started = ctx.session.scalar(
        select(Evidence.id)
        .where(Evidence.shipment_id == shipment_id, Evidence.step == EvidenceStep.PICKUP)
        .limit(1)
    )
    if started:
        raise Conflict("HANDOVER_STARTED", "One side already confirmed pickup. Check where the items are first.")
    offer = ctx.session.get(Offer, shipment.offer_id)
    release(ctx, offer, OfferState.CANCELLED_PRE_PICKUP, HoldState.RELEASED_PRE_PICKUP, "pickup missed")
    move(shipment, ShipmentState.CANCELLED_PRE_PICKUP)
    ctx.request_replan(f"Pickup of {offer.code} was missed", urgent=True)


def _settle_half_pickup(ctx: Ctx, shipment_id: uuid.UUID, disposition: str | None, note: str) -> None:
    """After close, a pickup only one side confirmed can no longer complete. Record where the lot is."""
    shipment = ctx.session.get(Shipment, shipment_id)
    if shipment.state != ShipmentState.READY_FOR_PICKUP or ctx.op.state != OperationState.CLEARANCE_CLOSED:
        return
    if disposition is None:
        raise Invalid("DISPOSITION_REQUIRED", "Say where the lot is now")
    offer = ctx.session.get(Offer, shipment.offer_id)
    release(ctx, offer, OfferState.CANCELLED_PRE_PICKUP, HoldState.RELEASED_PRE_PICKUP, "pickup never completed")
    move(shipment, ShipmentState.CANCELLED_PRE_PICKUP)
    lot = parts(ctx, offer)[0]
    move(lot, LotState.UNPLACED_AT_CLOSE)
    lot.disposition = f"{DISPOSITIONS[disposition]}: {note}"
