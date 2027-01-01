"""Handover evidence. Custody and receipt each need two people to say the same thing."""

import uuid
from datetime import timedelta

from sqlalchemy import select

from app.domain import cases, messages
from app.domain.codes import code_matches, fingerprint
from app.domain.context import Ctx
from app.domain.enums import (
    CaseType,
    Condition,
    EvidenceStep,
    HoldState,
    LotState,
    OfferState,
    OperationState,
    Role,
    ShipmentState,
    TaskType,
)
from app.domain.errors import Conflict, Invalid
from app.domain.offers import latest_pickup, parts, party_orgs, require_party
from app.domain.reasons import Reason
from app.domain.transitions import move
from app.persistence.models import Evidence, Offer, Shipment


def evidence_for(ctx: Ctx, shipment: Shipment, step: EvidenceStep) -> dict[str, Evidence]:
    rows = ctx.session.scalars(select(Evidence).where(Evidence.shipment_id == shipment.id, Evidence.step == step))
    return {e.role: e for e in rows}


def _party(ctx: Ctx, offer: Offer, *allowed: Role) -> Role:
    role = require_party(ctx, offer)
    ctx.require_role(*allowed)
    return role


def _check_identity(ctx: Ctx, shipment: Shipment, offer: Offer, step: str, code: str, lot_code: str) -> None:
    if not code_matches(shipment.id, step, code):
        ctx.emit(
            "CODE_REJECTED", shipment, f"{ctx.actor.name} entered a wrong or old {step} code for {offer.code}",
            lot_id=shipment.lot_id,
        )  # fmt: skip
        raise Conflict("INVALID_CODE", "That code is not valid for this handover", keep=True)
    if lot_code.strip().upper() != offer.terms["lot"].upper():
        raise Conflict("WRONG_LOT", f"This handover is for lot {offer.terms['lot']}, not {lot_code}")


def _record(ctx: Ctx, shipment: Shipment, step: EvidenceStep, role: Role, code: str | None, **facts) -> None:
    ctx.session.add(
        Evidence(
            id=uuid.uuid4(),
            operation_id=ctx.op.id,
            shipment_id=shipment.id,
            step=step,
            role=role,
            actor_id=ctx.actor.user_id,
            code_sha256=fingerprint(code) if code else None,
            attested_at=ctx.now,
            **facts,
        )
    )
    ctx.session.flush()


def attest_pickup(
    ctx: Ctx, shipment: Shipment, *, code: str, lot_code: str, quantity: int, note: str | None = None
) -> Shipment:
    """Supplier and carrier each confirm the load has left. One alone moves nothing."""
    offer = ctx.session.get(Offer, shipment.offer_id)
    role = _party(ctx, offer, Role.SUPPLIER, Role.CARRIER)
    signed = evidence_for(ctx, shipment, EvidenceStep.PICKUP)
    if role in signed and signed[role].quantity == quantity:
        return shipment
    if shipment.state != ShipmentState.READY_FOR_PICKUP:
        raise Conflict("PICKUP_CLOSED", "This load cannot be collected any more", state=shipment.state)
    if role in signed:
        raise Conflict("ALREADY_ATTESTED", "You already confirmed this pickup")
    if ctx.op.state != OperationState.ACTIVE:
        raise Conflict("DISPATCH_BLOCKED", f"No pickups while the operation is {ctx.op.state}")
    _check_identity(ctx, shipment, offer, "pickup", code, lot_code)
    if ctx.now < offer.pickup_end:
        raise Conflict("TOO_EARLY", f"Confirm once loading is finished, from {ctx.local(offer.pickup_end)}")
    latest = latest_pickup(ctx, offer)
    if ctx.now > latest:
        pickup_missed(ctx, shipment, offer)
        raise Conflict(Reason.PICKUP_WINDOW, f"Too late: the load had to leave by {ctx.local(latest)}", keep=True)
    if quantity != shipment.quantity:
        cases.open_case(
            ctx, CaseType.CUSTODY_CONFLICT, shipment, lot_id=shipment.lot_id,
            summary=f"{ctx.actor.name} counted {quantity} items for {offer.code}, expected {shipment.quantity}",
            suggestion="Recount at the gate. The whole lot must leave together.",
        )  # fmt: skip
        raise Conflict("QUANTITY_MISMATCH", f"Expected {shipment.quantity} items", keep=True)

    _record(ctx, shipment, EvidenceStep.PICKUP, role, code, quantity=quantity, note=note)
    both = len(signed) == 1
    ctx.emit(
        "PICKUP_ATTESTED", shipment, f"{ctx.actor.name} confirmed pickup of lot {offer.terms['lot']}",
        lot_id=shipment.lot_id, role=role, waiting_for_other=not both,
    )  # fmt: skip
    if both:
        lot, _, _, _ = parts(ctx, offer)
        move(shipment, ShipmentState.IN_CUSTODY)
        move(lot, LotState.PICKED_UP)
        shipment.picked_up_at = ctx.now
        ctx.bump()
        ctx.emit(
            "CUSTODY_TRANSFERRED", shipment, f"Lot {lot.code} left {offer.terms['gate']} with the carrier",
            lot_id=lot.id,
        )  # fmt: skip
        cases.settle(ctx, CaseType.PICKUP_MISSED, shipment.id, "Picked up")
        messages.send(ctx, "in_custody", party_orgs(ctx, offer)[Role.RECIPIENT], offer)
        ctx.enqueue(
            TaskType.CHECK_RECEIPT, f"check-receipt:{shipment.id}",
            due_at=offer.delivery_end + timedelta(minutes=15), entity_id=shipment.id,
        )  # fmt: skip
    return shipment


def attest_delivery(
    ctx: Ctx,
    shipment: Shipment,
    *,
    code: str,
    lot_code: str,
    quantity: int,
    condition: Condition | None = None,
    procurement_reference: str | None = None,
    intended_use: str | None = None,
    note: str | None = None,
) -> Shipment:
    """Carrier confirms delivery, recipient confirms receipt and the use it was bought for."""
    offer = ctx.session.get(Offer, shipment.offer_id)
    role = _party(ctx, offer, Role.CARRIER, Role.RECIPIENT)
    signed = evidence_for(ctx, shipment, EvidenceStep.DELIVERY)
    if role in signed and signed[role].quantity == quantity and signed[role].condition == condition:
        return shipment
    if shipment.state not in (ShipmentState.IN_CUSTODY, ShipmentState.DELIVERED_PENDING_RECEIPT):
        early = shipment.state == ShipmentState.READY_FOR_PICKUP
        why = "Nobody has collected this load yet" if early else "This delivery is already closed"
        raise Conflict("DELIVERY_CLOSED", why, state=shipment.state)
    if role in signed:
        raise Conflict("ALREADY_ATTESTED", "You already confirmed this delivery")
    _check_identity(ctx, shipment, offer, "delivery", code, lot_code)
    if ctx.now < offer.delivery_end:
        raise Conflict("TOO_EARLY", f"Confirm once unloading is finished, from {ctx.local(offer.delivery_end)}")
    _, demand, _, _ = parts(ctx, offer)
    if role == Role.RECIPIENT:
        if condition is None or not (intended_use or "").strip():
            raise Invalid("RECEIPT_INCOMPLETE", "State the condition and what the items will be used for")
        if procurement_reference != demand.procurement_reference:
            raise Invalid("WRONG_REFERENCE", f"This delivery is for {demand.procurement_reference}")

    _record(
        ctx, shipment, EvidenceStep.DELIVERY, role, code,
        quantity=quantity, condition=condition, procurement_reference=procurement_reference,
        intended_use=intended_use, note=note,
    )  # fmt: skip
    what = "delivery" if role == Role.CARRIER else "receipt"
    ctx.emit(
        f"{what.upper()}_ATTESTED", shipment, f"{ctx.actor.name} confirmed {what} of lot {offer.terms['lot']}",
        lot_id=shipment.lot_id, role=role, quantity=quantity, condition=condition,
    )  # fmt: skip
    if role == Role.CARRIER:
        move(shipment, ShipmentState.DELIVERED_PENDING_RECEIPT)
        move(parts(ctx, offer)[0], LotState.DELIVERED_RECEIPT_PENDING)
        shipment.delivered_at = ctx.now
    both = evidence_for(ctx, shipment, EvidenceStep.DELIVERY)
    if {Role.CARRIER, Role.RECIPIENT} <= set(both):
        _reconcile(ctx, shipment, offer, both)
    return shipment


def _reconcile(ctx: Ctx, shipment: Shipment, offer: Offer, both: dict[str, Evidence]) -> None:
    lot, demand, _, hold = parts(ctx, offer)
    receipt = both[Role.RECIPIENT]
    problems = []
    if any(e.quantity != shipment.quantity for e in both.values()):
        counts = f"carrier {both[Role.CARRIER].quantity}, recipient {receipt.quantity}"
        problems.append(f"expected {shipment.quantity} items ({counts})")
    if receipt.condition not in demand.conditions:
        problems.append(f"condition is {receipt.condition}")
    cases.settle(ctx, CaseType.RECEIPT_OVERDUE, shipment.id, "Both sides answered")
    if problems:
        move(shipment, ShipmentState.EXCEPTION)
        move(lot, LotState.EXCEPTION)
        move(offer, OfferState.EXCEPTION)
        cases.open_case(
            ctx, CaseType.RECEIPT_DISPUTE, shipment, lot_id=lot.id,
            summary=f"Lot {lot.code} receipt does not match: {'; '.join(problems)}",
            suggestion="Settle it with both sides. None of this lot counts as reused.",
        )  # fmt: skip
        return
    move(shipment, ShipmentState.RECEIPT_VERIFIED)
    move(lot, LotState.REUSE_INTENT_VERIFIED)
    move(offer, OfferState.COMPLETED)
    move(hold, HoldState.RELEASED_ON_COMPLETION)
    shipment.received_at = offer.closed_at = hold.released_at = ctx.now
    offer.close_reason = "delivered and receipt verified"
    demand.reserved_quantity -= shipment.quantity
    demand.fulfilled_quantity += shipment.quantity
    ctx.bump()
    ctx.emit(
        "REUSE_INTENT_VERIFIED", shipment,
        f"Lot {lot.code} received in {receipt.condition.lower()} condition for {demand.procurement_reference}",
        lot_id=lot.id, intended_use=receipt.intended_use, mass_g=offer.mass_g,
    )  # fmt: skip
    for org_id in party_orgs(ctx, offer).values():
        messages.send(ctx, "received", org_id, offer)


def attest_installed(ctx: Ctx, shipment: Shipment, *, note: str) -> Shipment:
    """Optional later proof that the items were actually installed. Never inferred."""
    offer = ctx.session.get(Offer, shipment.offer_id)
    role = _party(ctx, offer, Role.RECIPIENT)
    if shipment.installed_at:
        return shipment
    if shipment.state != ShipmentState.RECEIPT_VERIFIED:
        raise Conflict("RECEIPT_FIRST", "Confirm the receipt before confirming installation")
    lot, _, _, _ = parts(ctx, offer)
    _record(ctx, shipment, EvidenceStep.INSTALLED, role, None, quantity=shipment.quantity, note=note)
    move(lot, LotState.REUSE_INSTALLED_VERIFIED)
    shipment.installed_at = ctx.now
    ctx.emit("REUSE_INSTALLED", shipment, f"Lot {lot.code} confirmed installed", lot_id=lot.id, note=note)
    return shipment


def pickup_missed(ctx: Ctx, shipment: Shipment, offer: Offer) -> None:
    cases.open_case(
        ctx, CaseType.PICKUP_MISSED, shipment, lot_id=shipment.lot_id,
        summary=f"Lot {offer.terms['lot']} was not picked up in time to reach {offer.terms['destination']}",
        suggestion="Release the booking so the agent can look for another option",
        reasons=[Reason.PICKUP_WINDOW], due_at=ctx.op.clearance_deadline,
    )  # fmt: skip


def receipt_overdue(ctx: Ctx, shipment: Shipment, offer: Offer) -> None:
    signed = evidence_for(ctx, shipment, EvidenceStep.DELIVERY)
    waiting = [r for r in (Role.CARRIER, Role.RECIPIENT) if r not in signed]
    cases.open_case(
        ctx, CaseType.RECEIPT_OVERDUE, shipment, lot_id=shipment.lot_id,
        summary=f"No delivery confirmation for lot {offer.terms['lot']} from the {' or '.join(waiting)}",
        suggestion="Call them. The lot stays unverified until both confirm.",
    )  # fmt: skip
