"""Offers and holds: from a planned trip to a commitment three parties signed, or back again."""

import hashlib
import json
import uuid
from dataclasses import replace
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.agent.snapshot import build_snapshot
from app.domain import cases, messages
from app.domain.context import Ctx
from app.domain.enums import (
    ACTIVE_HOLDS,
    CaseType,
    Decision,
    DemandState,
    HoldState,
    LotState,
    OfferState,
    OperationState,
    Role,
    ShipmentState,
    SlotState,
    TaskType,
)
from app.domain.errors import Conflict, Forbidden, NotFound
from app.domain.reasons import Reason
from app.domain.transitions import move
from app.persistence.models import (
    Acceptance,
    CarrierSlot,
    Demand,
    Evidence,
    Hold,
    MaterialLot,
    Offer,
    PlanRun,
    Shipment,
)
from app.planner.constraints import PlanBuilder
from app.planner.feasibility import aed, check_lot, check_match, check_trip
from app.planner.types import Edge

OPEN = (OfferState.PENDING_ACCEPTANCES, OfferState.ACCEPTED_ALL)


def required_roles(offer: Offer) -> set[Role]:
    roles = {Role.SUPPLIER, Role.RECIPIENT, Role.CARRIER}
    return roles | {Role.REVIEWER} if offer.needs_review else roles


def acceptances(ctx: Ctx, offer: Offer) -> dict[str, Acceptance]:
    rows = ctx.session.scalars(select(Acceptance).where(Acceptance.offer_id == offer.id))
    return {a.role: a for a in rows}


def parts(ctx: Ctx, offer: Offer) -> tuple[MaterialLot, Demand, CarrierSlot, Hold]:
    s = ctx.session
    hold = s.scalars(select(Hold).where(Hold.offer_id == offer.id)).one()
    return (
        s.get(MaterialLot, offer.lot_id),
        s.get(Demand, offer.demand_id),
        s.get(CarrierSlot, offer.slot_id),
        hold,
    )


def party_orgs(ctx: Ctx, offer: Offer) -> dict[Role, uuid.UUID]:
    lot, demand, slot, _ = parts(ctx, offer)
    return {
        Role.SUPPLIER: lot.supplier_org_id,
        Role.RECIPIENT: demand.recipient_org_id,
        Role.CARRIER: slot.carrier_org_id,
    }


def require_party(ctx: Ctx, offer: Offer) -> Role:
    """The caller must be this offer's own supplier, recipient or carrier."""
    role = ctx.actor.role if ctx.actor else None
    if role not in (Role.SUPPLIER, Role.RECIPIENT, Role.CARRIER):
        raise Forbidden("ROLE_NOT_ALLOWED", "Only the parties to this offer can do this")
    if party_orgs(ctx, offer)[role] != ctx.actor.org_id:
        raise NotFound("OFFER_NOT_FOUND", "No such offer")
    return role


def hash_terms(terms: dict) -> str:
    return hashlib.sha256(json.dumps(terms, sort_keys=True).encode()).hexdigest()


def create_offer(ctx: Ctx, edge: Edge, run: PlanRun) -> Offer:
    """Hold the lot, need, vehicle and budget for one planned trip and ask everyone involved."""
    ctx.require_active()
    s = ctx.session
    lot = s.get(MaterialLot, uuid.UUID(edge.lot_id), populate_existing=True)
    demand = s.get(Demand, uuid.UUID(edge.demand_id), populate_existing=True)
    slot = s.get(CarrierSlot, uuid.UUID(edge.slot_id), populate_existing=True)
    if lot.state != LotState.ELIGIBLE_AVAILABLE:
        raise Conflict(Reason.STALE_SNAPSHOT, f"Lot {lot.code} is no longer available", state=lot.state)

    previous = s.scalars(
        select(Offer).where(Offer.lot_id == lot.id).order_by(Offer.attempt.desc()).limit(1)
    ).one_or_none()
    number = s.scalar(select(func.count()).where(Offer.operation_id == ctx.op.id)) + 1
    offer_id = uuid.uuid4()
    terms = {
        "offer_id": str(offer_id),
        "policy_version": ctx.policy.version,
        "lot": lot.code,
        "item": lot.title,
        "quantity": edge.quantity,
        "need": demand.code,
        "procurement_reference": demand.procurement_reference,
        "destination": demand.location,
        "slot": slot.code,
        "vehicle": slot.vehicle.code,
        "gate": edge.gate,
        "pickup": [edge.pickup_start.isoformat(), edge.pickup_end.isoformat()],
        "delivery": [edge.delivery_start.isoformat(), edge.delivery_end.isoformat()],
        "lot_price_fils": edge.lot_price_fils,
        "carrier_quote_fils": edge.carrier_quote_fils,
        "landed_cost_fils": edge.landed_fils,
    }
    offer = Offer(
        id=offer_id,
        operation_id=ctx.op.id,
        code=f"O-{number}",
        lot_id=lot.id,
        demand_id=demand.id,
        slot_id=slot.id,
        plan_run_id=run.id,
        supersedes_id=previous.id if previous else None,
        state=OfferState.PENDING_ACCEPTANCES,
        attempt=previous.attempt + 1 if previous else 1,
        policy_version=ctx.policy.version,
        terms=terms,
        terms_hash=hash_terms(terms),
        quantity=edge.quantity,
        mass_g=edge.mass_g,
        lot_price_fils=edge.lot_price_fils,
        carrier_quote_fils=edge.carrier_quote_fils,
        landed_cost_fils=edge.landed_fils,
        pickup_start=edge.pickup_start,
        pickup_end=edge.pickup_end,
        delivery_start=edge.delivery_start,
        delivery_end=edge.delivery_end,
        slack_minutes=edge.slack_minutes,
        expires_at=edge.expires_at,
        needs_review=edge.needs_review,
        created_at=ctx.now,
    )
    s.add(offer)
    move(lot, LotState.HELD)
    lot.offer_attempts += 1
    demand.reserved_quantity += edge.quantity
    try:
        s.flush()
        s.add(
            Hold(
                id=uuid.uuid4(),
                operation_id=ctx.op.id,
                offer_id=offer.id,
                lot_id=lot.id,
                demand_id=demand.id,
                slot_id=slot.id,
                vehicle_no=slot.vehicle.resource_no,
                block_start=slot.block_start,
                block_end=slot.block_end,
                state=HoldState.SOFT_ACTIVE,
                quantity=edge.quantity,
                cost_fils=edge.landed_fils,
                created_at=ctx.now,
            )
        )
        s.flush()
    except IntegrityError as err:
        raise Conflict(Reason.VEHICLE_CONFLICT, "The lot, slot or vehicle is already held") from err

    ctx.emit(
        "OFFER_CREATED", offer,
        f"Offer {offer.code}: lot {lot.code} to {demand.location} via {slot.code}, "
        f"{aed(offer.landed_cost_fils)}, answers due {ctx.local(offer.expires_at)}",
        lot_id=lot.id, plan_run=run.number, supersedes=previous.code if previous else None,
    )  # fmt: skip
    for role, org_id in party_orgs(ctx, offer).items():
        messages.send(ctx, f"offer_{role}", org_id, offer)
    if offer.needs_review:
        cases.open_case(
            ctx, CaseType.COST_REVIEW, offer, lot_id=lot.id, role=Role.REVIEWER,
            summary=f"Offer {offer.code} costs {aed(offer.landed_cost_fils)}, "
            f"above the automatic limit of {aed(ctx.policy.auto_authority_fils)}",
            suggestion="Approve or refuse these exact terms",
            reasons=[Reason.APPROVAL_REQUIRED], due_at=offer.expires_at,
        )  # fmt: skip
    ctx.enqueue(
        TaskType.EXPIRE_OFFER, f"expire:{offer.id}", due_at=offer.expires_at, entity_id=offer.id, priority=2
    )
    remind_at = max(ctx.now, offer.expires_at - timedelta(minutes=5))
    ctx.enqueue(TaskType.REMIND_ACCEPTANCES, f"remind:{offer.id}", due_at=remind_at, entity_id=offer.id)
    return offer


def release(ctx: Ctx, offer: Offer, offer_state: OfferState, hold_state: HoldState, reason: str) -> None:
    """Give back everything an offer holds. Refuses to run twice, so counters cannot drift."""
    lot, demand, _, hold = parts(ctx, offer)
    move(offer, offer_state)
    move(hold, hold_state)
    move(lot, LotState.ELIGIBLE_AVAILABLE)
    offer.closed_at = hold.released_at = ctx.now
    offer.close_reason = reason
    demand.reserved_quantity -= hold.quantity
    for case_type in (CaseType.COST_REVIEW, CaseType.MESSAGE_NEEDS_ACTION):
        cases.settle(ctx, case_type, offer.id, "The offer closed")
    ctx.session.flush()


def _tell_parties(ctx: Ctx, offer: Offer, template: str, **extra) -> None:
    for org_id in party_orgs(ctx, offer).values():
        messages.send(ctx, template, org_id, offer, **extra)


def _step_back(ctx: Ctx, offer: Offer, role: Role, reason: str) -> None:
    """Whoever pulled out is not asked again until they confirm afresh."""
    lot, demand, slot, _ = parts(ctx, offer)
    if role == Role.SUPPLIER:
        move(lot, LotState.WITHDRAWN)
        lot.disposition = f"Withdrawn by supplier: {reason}"
    elif role == Role.RECIPIENT:
        demand.state, demand.cancel_reason = DemandState.CANCELLED, reason
    elif role == Role.CARRIER:
        # The reason may be the vehicle itself, so none of its free runs is offered either.
        held = select(Hold.slot_id).where(Hold.state.in_(ACTIVE_HOLDS))
        runs = select(CarrierSlot).where(CarrierSlot.vehicle_id == slot.vehicle_id, CarrierSlot.id.not_in(held))
        for run in ctx.session.scalars(runs.where(CarrierSlot.state == SlotState.CONFIRMED)):
            run.state = SlotState.WITHDRAWN


def decide(ctx: Ctx, offer: Offer, decision: Decision, terms_hash: str, reason: str | None) -> Offer:
    """Record one party's answer to these exact terms."""
    if ctx.actor and ctx.actor.role == Role.REVIEWER:
        role = Role.REVIEWER
        if not offer.needs_review:
            raise Conflict("REVIEW_NOT_NEEDED", "This offer is inside the automatic limit")
    else:
        role = require_party(ctx, offer)
    signed = acceptances(ctx, offer)
    if role in signed:
        if signed[role].decision == decision and signed[role].terms_hash == terms_hash:
            return offer
        raise Conflict("ALREADY_DECIDED", "You already answered this offer", decision=signed[role].decision)
    if terms_hash != offer.terms_hash:
        raise Conflict("STALE_TERMS", "These are not the current terms. Refresh and read them again.")
    if offer.state != OfferState.PENDING_ACCEPTANCES:
        raise Conflict("OFFER_CLOSED", f"Offer {offer.code} is {offer.state}", state=offer.state)
    if ctx.now >= offer.expires_at:
        raise Conflict("OFFER_EXPIRED", f"Offer {offer.code} expired at {ctx.local(offer.expires_at)}")

    ctx.session.add(
        Acceptance(
            id=uuid.uuid4(),
            offer_id=offer.id,
            role=role,
            actor_id=ctx.actor.user_id,
            decision=decision,
            terms_hash=terms_hash,
            policy_version=ctx.policy.version,
            amount_fils=offer.landed_cost_fils if role in (Role.REVIEWER, Role.RECIPIENT) else None,
            reason=reason,
            decided_at=ctx.now,
        )
    )
    ctx.session.flush()
    verb = "accepted" if decision == Decision.ACCEPT else "declined"
    ctx.emit(
        f"OFFER_{verb.upper()}", offer, f"{ctx.actor.name} {verb} offer {offer.code}",
        lot_id=offer.lot_id, role=role, note=reason,
    )  # fmt: skip

    if decision == Decision.DECLINE:
        release(ctx, offer, OfferState.DECLINED, HoldState.RELEASED_PRE_PICKUP, f"declined by {role}")
        if role == Role.SUPPLIER:
            lot = ctx.session.get(MaterialLot, offer.lot_id)
            move(lot, LotState.REVIEW_REQUIRED)
            lot.confirmed_at = lot.confirmed_by = None
        elif role == Role.CARRIER:
            _step_back(ctx, offer, role, reason or "declined")
        _tell_parties(ctx, offer, "closed", reason=f"declined by the {role}")
        ctx.request_replan(f"Offer {offer.code} declined by {role}", urgent=True)
        return offer

    if role == Role.REVIEWER:
        cases.settle(ctx, CaseType.COST_REVIEW, offer.id, "Approved")
    if required_roles(offer) <= set(signed) | {role}:
        move(offer, OfferState.ACCEPTED_ALL)
        ctx.enqueue(TaskType.COMMIT_OFFER, f"commit:{offer.id}", entity_id=offer.id, priority=0)
    return offer


def commit_blockers(ctx: Ctx, offer: Offer) -> list[str]:
    """Re-check the whole trip against current facts, as if it were being offered now."""
    snapshot = build_snapshot(ctx.session, ctx.op, ctx.policy, ctx.now, without_offer=offer)
    snapshot = replace(snapshot, policy=replace(snapshot.policy, min_decision_minutes=0))
    lot = next(x for x in snapshot.lots if x.id == str(offer.lot_id))
    demand = next((x for x in snapshot.demands if x.id == str(offer.demand_id)), None)
    slot = next((x for x in snapshot.slots if x.id == str(offer.slot_id)), None)
    if demand is None or slot is None:
        return [Reason.STALE_SNAPSHOT]
    findings = check_lot(lot, snapshot.policy) or check_match(lot, demand)
    if findings:
        return [f.code for f in findings]
    findings, edge = check_trip(snapshot, lot, demand, slot)
    if edge is None:
        return [f.code for f in findings]
    same = (edge.landed_fils, edge.pickup_start, edge.delivery_end, edge.quantity) == (
        offer.landed_cost_fils,
        offer.pickup_start,
        offer.delivery_end,
        offer.quantity,
    )
    if not same:
        return [Reason.STALE_SNAPSHOT]
    blocker = PlanBuilder(snapshot).blocker(edge)
    return [blocker] if blocker else []


def commit(ctx: Ctx, offer: Offer) -> bool:
    """Turn a fully accepted offer into one booking and one shipment. Safe to call again."""
    if offer.state != OfferState.ACCEPTED_ALL or ctx.op.state == OperationState.PAUSED:
        return False
    signed = acceptances(ctx, offer)
    valid = all(
        role in signed and signed[role].decision == Decision.ACCEPT and signed[role].terms_hash == offer.terms_hash
        for role in required_roles(offer)
    )
    blockers = commit_blockers(ctx, offer) if valid else [Reason.APPROVAL_REQUIRED]
    if ctx.op.state != OperationState.ACTIVE:
        blockers = [Reason.DEADLINE_BUFFER]
    if blockers:
        reason = str(blockers[0])
        release(ctx, offer, OfferState.SUPERSEDED, HoldState.RELEASED_PRE_PICKUP, reason)
        ctx.emit(
            "COMMIT_BLOCKED", offer, f"Offer {offer.code} could not be booked: {reason}",
            lot_id=offer.lot_id, reason=reason, blockers=[str(b) for b in blockers],
        )  # fmt: skip
        _tell_parties(ctx, offer, "closed", reason="it is no longer possible in time or in budget")
        ctx.request_replan(f"Offer {offer.code} could not be booked", urgent=True)
        return False

    lot, demand, _, hold = parts(ctx, offer)
    move(offer, OfferState.COMMITTED)
    move(hold, HoldState.COMMITTED_ACTIVE)
    move(lot, LotState.RESERVED)
    offer.committed_at = ctx.now
    shipment = Shipment(
        id=uuid.uuid4(),
        operation_id=ctx.op.id,
        offer_id=offer.id,
        hold_id=hold.id,
        lot_id=lot.id,
        demand_id=demand.id,
        slot_id=offer.slot_id,
        state=ShipmentState.READY_FOR_PICKUP,
        quantity=offer.quantity,
        created_at=ctx.now,
    )
    ctx.session.add(shipment)
    ctx.session.flush()
    ctx.bump()
    ctx.emit(
        "OFFER_COMMITTED", offer,
        f"Booked {offer.code}: lot {lot.code} to {demand.location}, pickup {ctx.local(offer.pickup_start)}",
        lot_id=lot.id, shipment=str(shipment.id),
    )  # fmt: skip
    _tell_parties(ctx, offer, "committed")
    ctx.enqueue(TaskType.PREPARE_PICKUP, f"prepare:{shipment.id}", entity_id=shipment.id)
    watch_pickup(ctx, offer, shipment)
    return True


def watch_pickup(ctx: Ctx, offer: Offer, shipment: Shipment) -> None:
    """Look again right after the last moment this load could still leave."""
    due = latest_pickup(ctx, offer) + timedelta(minutes=1)
    ctx.enqueue(TaskType.CHECK_PICKUP, f"check-pickup:{shipment.id}:{due:%H%M}", due_at=due, entity_id=shipment.id)


def latest_pickup(ctx: Ctx, offer: Offer):
    """Last moment the load can leave and still arrive inside every window."""
    _, demand, slot, _ = parts(ctx, offer)
    after_pickup = offer.delivery_end - offer.pickup_end
    cutoff = ctx.op.clearance_deadline - timedelta(minutes=ctx.policy.clearance_buffer_minutes)
    return min(demand.receive_until - after_pickup, slot.block_end - after_pickup, cutoff)


def cancel(ctx: Ctx, offer: Offer, reason: str) -> Offer:
    """A party pulls out before pickup. After pickup this opens a case for a person instead."""
    role = require_party(ctx, offer)
    if offer.state in (OfferState.CANCELLED_PRE_PICKUP, OfferState.DECLINED):
        return offer
    _undo(ctx, offer, OfferState.DECLINED, f"{'withdrawn' if offer.state in OPEN else 'cancelled'} by {role}")
    _step_back(ctx, offer, role, reason)
    ctx.emit(
        "OFFER_CANCELLED", offer, f"{ctx.actor.name} cancelled {offer.code}: {reason}",
        lot_id=offer.lot_id, reason=Reason.COUNTERPARTY_CANCELLED, role=role,
    )  # fmt: skip
    _tell_parties(ctx, offer, "closed", reason=f"cancelled by the {role}")
    ctx.request_replan(f"{offer.code} cancelled by {role}", urgent=True)
    return offer


def reopen(ctx: Ctx, offer: Offer, what: str) -> Role:
    """Close an offer because one side's facts changed. Nobody steps back, so they can all be asked again."""
    role = require_party(ctx, offer)
    _undo(ctx, offer, OfferState.SUPERSEDED, f"changed by {role}")
    # Someone asked for this change, so it does not use up one of the tries for the lot.
    ctx.session.get(MaterialLot, offer.lot_id).offer_attempts -= 1
    ctx.emit(
        "OFFER_REOPENED", offer, f"{ctx.actor.name} changed {offer.code}: {what}",
        lot_id=offer.lot_id, role=role,
    )  # fmt: skip
    _tell_parties(ctx, offer, "closed", reason=f"the {role} changed a time, a price or a number")
    return role


def drop_too_late(ctx: Ctx, reason: str) -> tuple[list[Offer], list[Offer]]:
    """After the closing time changed: keep every trip that still gets out in time and free the others."""
    live = select(Offer).where(Offer.operation_id == ctx.op.id, Offer.state.in_((*OPEN, OfferState.COMMITTED)))
    cutoff = ctx.op.clearance_deadline - timedelta(minutes=ctx.policy.clearance_buffer_minutes)
    kept, dropped = [], []
    for offer in ctx.session.scalars(live.order_by(Offer.code)).all():
        if not can_undo(ctx, offer):
            continue
        if offer.pickup_end <= cutoff:
            kept.append(offer)
            if offer.state == OfferState.COMMITTED:
                shipment = ctx.session.scalars(select(Shipment).where(Shipment.offer_id == offer.id)).one()
                watch_pickup(ctx, offer, shipment)
            continue
        _undo(ctx, offer, OfferState.SUPERSEDED, reason)
        # Nobody here pulled out, so it does not use up one of the tries for the lot.
        ctx.session.get(MaterialLot, offer.lot_id).offer_attempts -= 1
        _tell_parties(ctx, offer, "closed", reason=reason)
        dropped.append(offer)
    return kept, dropped


def _undo(ctx: Ctx, offer: Offer, if_open: OfferState, reason: str) -> None:
    """Free everything before pickup. Once a handover has started, a person has to settle it."""
    if offer.state == OfferState.COMPLETED:
        raise Conflict(Reason.CUSTODY_ALREADY_TRANSFERRED, "This delivery is already complete")
    if offer.state in OPEN:
        release(ctx, offer, if_open, HoldState.RELEASED_PRE_PICKUP, reason)
    elif offer.state == OfferState.COMMITTED:
        shipment = ctx.session.scalars(select(Shipment).where(Shipment.offer_id == offer.id)).one()
        started = ctx.session.scalar(select(Evidence.id).where(Evidence.shipment_id == shipment.id).limit(1))
        if shipment.state != ShipmentState.READY_FOR_PICKUP or started:
            cases.open_case(
                ctx, CaseType.CUSTODY_CONFLICT, shipment, lot_id=offer.lot_id,
                summary=f"{ctx.actor.name} tried to cancel {offer.code} after handover started",
                suggestion="Agree a safe destination with everyone involved. The agent will not reroute it.",
                reasons=[Reason.CUSTODY_ALREADY_TRANSFERRED],
            )  # fmt: skip
            raise Conflict(
                Reason.CUSTODY_ALREADY_TRANSFERRED,
                "The items are already being handed over. A coordinator has been asked to step in.",
                keep=True,
            )
        release(ctx, offer, OfferState.CANCELLED_PRE_PICKUP, HoldState.RELEASED_PRE_PICKUP, reason)
        move(shipment, ShipmentState.CANCELLED_PRE_PICKUP)
    else:
        raise Conflict("OFFER_CLOSED", f"Offer {offer.code} is {offer.state}", state=offer.state)


def can_undo(ctx: Ctx, offer: Offer) -> bool:
    """Still open or booked, and no handover has started."""
    if offer.state != OfferState.COMMITTED:
        return offer.state in OPEN
    shipment = ctx.session.scalars(select(Shipment).where(Shipment.offer_id == offer.id)).one()
    started = ctx.session.scalar(select(Evidence.id).where(Evidence.shipment_id == shipment.id).limit(1))
    return shipment.state == ShipmentState.READY_FOR_PICKUP and started is None


def expire(ctx: Ctx, offer: Offer) -> bool:
    """Close an unanswered offer. Once everyone accepted, the commit check decides instead."""
    if offer.state != OfferState.PENDING_ACCEPTANCES or ctx.now < offer.expires_at:
        return False
    waiting = sorted(required_roles(offer) - set(acceptances(ctx, offer)))
    release(ctx, offer, OfferState.EXPIRED, HoldState.EXPIRED, "no answer in time")
    ctx.emit(
        "OFFER_EXPIRED", offer, f"Offer {offer.code} expired without an answer from {', '.join(waiting)}",
        lot_id=offer.lot_id, waiting_for=waiting,
    )  # fmt: skip
    _tell_parties(ctx, offer, "expired")
    ctx.request_replan(f"Offer {offer.code} expired")
    return True
