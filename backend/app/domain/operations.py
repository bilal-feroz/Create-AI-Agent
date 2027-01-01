"""Operation lifecycle: activate, pause, close at the deadline, reconcile."""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import select

from app.domain import asks, cases
from app.domain.context import Ctx
from app.domain.enums import (
    CaseState,
    CaseType,
    HoldState,
    LotState,
    OfferState,
    OperationState,
    Role,
    ShipmentState,
    TaskType,
)
from app.domain.errors import Conflict, Forbidden, Invalid
from app.domain.offers import OPEN, drop_too_late, release
from app.domain.reasons import Reason
from app.domain.transitions import move
from app.persistence.models import Evidence, ExceptionCase, MaterialLot, Offer, OperationPolicy, Shipment

MAX_ADVANCE = timedelta(minutes=120)
MAX_MOVE = timedelta(hours=4)


def activate(ctx: Ctx) -> None:
    """Start or resume. Resuming also retries bookings that were waiting."""
    ctx.require_role(Role.COORDINATOR)
    resuming = ctx.op.state == OperationState.PAUSED
    if ctx.now >= ctx.op.clearance_deadline:
        raise Conflict(Reason.DEADLINE_BUFFER, "The clearance deadline has passed")
    move(ctx.op, OperationState.ACTIVE)
    verb = "resumed" if resuming else "activated"
    ctx.emit(f"OPERATION_{verb.upper()}", ctx.op, f"Operation {verb}")
    _close_at_deadline(ctx)
    ctx.request_replan(f"Operation {verb}")
    waiting = ctx.session.scalars(
        select(Offer).where(Offer.operation_id == ctx.op.id, Offer.state == OfferState.ACCEPTED_ALL)
    )
    for offer in waiting:
        key = f"commit:{offer.id}:resume:{ctx.op.snapshot_version}"
        ctx.enqueue(TaskType.COMMIT_OFFER, key, entity_id=offer.id, priority=0)


def _close_at_deadline(ctx: Ctx) -> None:
    due = ctx.op.clearance_deadline
    key = f"close-clearance:{due:%Y%m%d%H%M}"
    ctx.enqueue(TaskType.CLOSE_CLEARANCE, key, due_at=due, entity_id=ctx.op.id, priority=3)


def move_deadline(ctx: Ctx, target: datetime) -> None:
    """The venue wants the floor back at another time. Every booked trip that still fits stays as it is."""
    ctx.require_role(Role.COORDINATOR)
    if ctx.op.state not in (OperationState.ACTIVE, OperationState.PAUSED):
        raise Conflict("NOT_RUNNING", "The closing time can change while the agent works", state=ctx.op.state)
    before = ctx.op.clearance_deadline
    if target == before:
        raise Invalid("SAME_TIME", "That is already the closing time")
    if target - timedelta(minutes=ctx.policy.clearance_buffer_minutes) <= ctx.now:
        raise Invalid("DEADLINE_TOO_SOON", "Nothing could leave before that time")
    if abs(target - before) > MAX_MOVE:
        raise Invalid("DEADLINE_TOO_FAR", "Move the closing time by four hours or less")
    ctx.op.clearance_deadline = target
    _close_at_deadline(ctx)
    kept, dropped = drop_too_late(ctx, f"the venue now closes at {ctx.local(target)}")
    outcome = (
        f"{len(kept)} of {len(kept) + len(dropped)} trips still fit" if kept or dropped else "No trip is open"
    )
    ctx.emit(
        "DEADLINE_MOVED", ctx.op,
        f"Closing time moved from {ctx.local(before)} to {ctx.local(target)}. {outcome}.",
        kept=[o.code for o in kept], dropped=[o.code for o in dropped],
    )  # fmt: skip
    ctx.request_replan(f"The venue now closes at {ctx.local(target)}", urgent=True)


def pause(ctx: Ctx, reason: str) -> None:
    """Stop new offers, bookings and pickups. Expiry and deliveries still run."""
    ctx.require_role(Role.COORDINATOR)
    move(ctx.op, OperationState.PAUSED)
    ctx.emit("OPERATION_PAUSED", ctx.op, f"Operation paused: {reason}")


def change_policy(ctx: Ctx, changes: dict) -> OperationPolicy:
    """Limits are versioned. The old row stays, so past approvals still show what applied."""
    ctx.require_role(Role.COORDINATOR)
    old = ctx.policy
    values = {
        c.key: getattr(old, c.key)
        for c in OperationPolicy.__table__.columns
        if c.key not in ("id", "version", "active", "created_by")
    }
    old.active = False
    ctx.session.flush()
    new = OperationPolicy(
        id=uuid.uuid4(), version=old.version + 1, created_by=ctx.actor.user_id, **{**values, **changes}
    )
    ctx.session.add(new)
    ctx.session.flush()
    ctx.policy = new
    ctx.emit("POLICY_CHANGED", ctx.op, f"Policy is now version {new.version}", changes=changes)
    ctx.request_replan("Policy changed")
    return new


def close_clearance(ctx: Ctx) -> bool:
    """At the deadline: no more pickups. Whatever did not leave is recorded as unplaced."""
    if ctx.op.state not in (OperationState.ACTIVE, OperationState.PAUSED):
        return False
    if ctx.now < ctx.op.clearance_deadline:
        return False
    offers = ctx.session.scalars(
        select(Offer).where(Offer.operation_id == ctx.op.id, Offer.state.in_((*OPEN, OfferState.COMMITTED)))
    ).all()
    for offer in offers:
        if offer.state in OPEN:
            release(ctx, offer, OfferState.SUPERSEDED, HoldState.RELEASED_PRE_PICKUP, "clearance closed")
            continue
        shipment = ctx.session.scalars(select(Shipment).where(Shipment.offer_id == offer.id)).one()
        if shipment.state != ShipmentState.READY_FOR_PICKUP:
            continue
        if ctx.session.scalar(select(Evidence.id).where(Evidence.shipment_id == shipment.id).limit(1)):
            cases.open_case(
                ctx, CaseType.CUSTODY_CONFLICT, shipment, lot_id=offer.lot_id,
                summary=f"Only one side confirmed pickup of {offer.code} before clearance closed",
                suggestion="Find out where the items are and record it",
                reasons=[Reason.DEADLINE_BUFFER],
            )  # fmt: skip
        else:
            release(ctx, offer, OfferState.CANCELLED_PRE_PICKUP, HoldState.RELEASED_PRE_PICKUP,
                    "not picked up before clearance closed")  # fmt: skip
            move(shipment, ShipmentState.CANCELLED_PRE_PICKUP)
            cases.settle(ctx, CaseType.PICKUP_MISSED, shipment.id, "Clearance closed")
    asks.withdraw_all(ctx, "the venue is closed")
    move(ctx.op, OperationState.CLEARANCE_CLOSED)
    ctx.bump()
    ctx.emit("CLEARANCE_CLOSED", ctx.op, "Clearance deadline reached. No more pickups.")

    lots = ctx.session.scalars(
        select(MaterialLot)
        .where(MaterialLot.operation_id == ctx.op.id, MaterialLot.state == LotState.ELIGIBLE_AVAILABLE)
        .order_by(MaterialLot.code)
    ).all()
    for lot in lots:
        move(lot, LotState.UNPLACED_AT_CLOSE)
        ctx.emit("LOT_UNPLACED", lot, f"Lot {lot.code} had no verified next use at close", lot_id=lot.id,
                 reason=Reason.NO_FEASIBLE_ALTERNATIVE)  # fmt: skip
        cases.open_case(
            ctx, CaseType.NO_FEASIBLE_ALTERNATIVE, lot, lot_id=lot.id,
            summary=f"Lot {lot.code} is unplaced. What happened to it?",
            suggestion="Record what was really done with it. The agent will not assume recycling or landfill.",
            reasons=[Reason.NO_FEASIBLE_ALTERNATIVE],
        )  # fmt: skip
    return True


def reconcile(ctx: Ctx) -> None:
    ctx.require_role(Role.COORDINATOR)
    moving = ctx.session.scalars(
        select(Shipment.id).where(
            Shipment.operation_id == ctx.op.id,
            Shipment.state.in_((ShipmentState.IN_CUSTODY, ShipmentState.DELIVERED_PENDING_RECEIPT)),
        )
    ).all()
    open_cases = ctx.session.scalars(
        select(ExceptionCase.id).where(
            ExceptionCase.operation_id == ctx.op.id, ExceptionCase.state == CaseState.OPEN
        )
    ).all()
    if moving or open_cases:
        raise Conflict(
            "OUTCOMES_OUTSTANDING",
            f"{len(moving)} deliveries and {len(open_cases)} cases are still open",
            deliveries=len(moving),
            cases=len(open_cases),
        )
    move(ctx.op, OperationState.RECONCILED)
    ctx.emit("OPERATION_RECONCILED", ctx.op, "Every outcome is accounted for")


def advance_clock(ctx: Ctx, target: datetime) -> None:
    """Move the demo clock forward. A real clock can never be moved."""
    ctx.require_role(Role.COORDINATOR)
    if ctx.op.clock_mode != "simulated" or not ctx.op.synthetic:
        raise Forbidden("REAL_CLOCK", "Only a synthetic operation has a clock you can move")
    if target <= ctx.now:
        raise Invalid("CLOCK_BACKWARDS", "The clock only moves forward")
    if target - ctx.now > MAX_ADVANCE:
        raise Invalid("CLOCK_JUMP_TOO_LARGE", "Move the clock by two hours or less at a time")
    before = ctx.now
    ctx.op.simulated_now = ctx.now = target
    ctx.bump()
    ctx.emit("CLOCK_ADVANCED", ctx.op, f"Demo clock moved from {ctx.local(before)} to {ctx.local(target)}")
