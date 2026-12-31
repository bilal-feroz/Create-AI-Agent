"""Every number shown is counted here from stored records. Each lot is in exactly one bucket."""

import uuid
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.enums import ACTIVE_HOLDS, DemandState, HoldState, LotState, OfferState, TaskState
from app.persistence.models import Demand, DomainEvent, Hold, MaterialLot, Offer, Operation, OutboxTask

BUCKETS: list[tuple[str, str, tuple[LotState, ...]]] = [
    ("available", "Looking for a match", (LotState.ELIGIBLE_AVAILABLE,)),
    ("held", "Offered, not booked", (LotState.HELD,)),
    ("committed", "Booked, not collected", (LotState.RESERVED,)),
    ("in_custody", "With the carrier", (LotState.PICKED_UP,)),
    ("receipt_pending", "Delivered, not confirmed", (LotState.DELIVERED_RECEIPT_PENDING,)),
    ("verified", "Received for reuse", (LotState.REUSE_INTENT_VERIFIED, LotState.REUSE_INSTALLED_VERIFIED)),
    ("exception", "Disputed", (LotState.EXCEPTION,)),
    ("unplaced", "Unplaced at close", (LotState.UNPLACED_AT_CLOSE,)),
]


class Bucket(BaseModel):
    key: str
    label: str
    mass_g: int
    lots: list[str]


class NeedCounts(BaseModel):
    open: int
    reserved: int
    fulfilled: int
    cancelled: int


class Recovery(BaseModel):
    """One cancelled booking or offer and what replaced it."""

    lot: str
    from_offer: str
    to_offer: str | None
    cancelled_at: datetime
    minutes_to_offer: int | None
    minutes_to_booking: int | None
    processing_ms: int | None
    cost_change_fils: int | None


class Integrity(BaseModel):
    """All of these have to be zero."""

    lots_held_twice: int
    slots_held_twice: int
    needs_over_allocated: int
    failed_tasks: int


class Metrics(BaseModel):
    as_of: datetime
    eligible_mass_g: int
    buckets: list[Bucket]
    excluded_mass_g: int
    excluded_lots: list[str]
    installed_mass_g: int
    verified_share: float | None
    held_cost_fils: int
    committed_cost_fils: int
    completed_cost_fils: int
    needs: NeedCounts
    recoveries: list[Recovery]
    integrity: Integrity


def mass(lot: MaterialLot) -> int:
    return (lot.quantity or 0) * (lot.unit_mass_g or 0)


def compute(session: Session, op: Operation, now: datetime) -> Metrics:
    def rows(model, *where):
        return session.scalars(select(model).where(model.operation_id == op.id, *where)).all()

    lots = sorted(rows(MaterialLot), key=lambda x: x.code)
    offers = {o.id: o for o in rows(Offer)}
    holds = rows(Hold)
    buckets = []
    for key, label, states in BUCKETS:
        inside = [x for x in lots if x.state in states]
        buckets.append(Bucket(key=key, label=label, mass_g=sum(map(mass, inside)), lots=[x.code for x in inside]))
    eligible = sum(b.mass_g for b in buckets)
    verified = next(b.mass_g for b in buckets if b.key == "verified")
    excluded = [x for x in lots if x.state == LotState.EXCLUDED]

    def cost(state: HoldState) -> int:
        return sum(h.cost_fils for h in holds if h.state == state)

    completed = sum(o.landed_cost_fils for o in offers.values() if o.state == OfferState.COMPLETED)
    return Metrics(
        as_of=now,
        eligible_mass_g=eligible,
        buckets=buckets,
        excluded_mass_g=sum(map(mass, excluded)),
        excluded_lots=[x.code for x in excluded],
        installed_mass_g=sum(mass(x) for x in lots if x.state == LotState.REUSE_INSTALLED_VERIFIED),
        verified_share=verified / eligible if eligible else None,
        held_cost_fils=cost(HoldState.SOFT_ACTIVE),
        committed_cost_fils=cost(HoldState.COMMITTED_ACTIVE) + completed,
        completed_cost_fils=completed,
        needs=_needs(rows(Demand)),
        recoveries=_recoveries(session, op.id, lots, offers),
        integrity=_integrity(session, op.id, holds, rows(Demand)),
    )


def need_status(d: Demand) -> str:
    if d.state != DemandState.VERIFIED_OPEN:
        return d.state
    if d.fulfilled_quantity == d.quantity:
        return "FULFILLED"
    return "RESERVED" if d.reserved_quantity else "OPEN"


def _needs(demands) -> NeedCounts:
    found = [need_status(d) for d in demands]
    return NeedCounts(**{k: found.count(k.upper()) for k in ("open", "reserved", "fulfilled", "cancelled")})


def _recoveries(session: Session, op_id: uuid.UUID, lots, offers: dict[uuid.UUID, Offer]) -> list[Recovery]:
    codes = {x.id: x.code for x in lots}
    cancelled = session.scalars(
        select(DomainEvent)
        .where(DomainEvent.operation_id == op_id, DomainEvent.type == "OFFER_CANCELLED")
        .order_by(DomainEvent.seq)
    )
    out = []
    for event in cancelled:
        old = offers[event.entity_id]
        new = next((o for o in offers.values() if o.supersedes_id == old.id), None)

        def minutes(at: datetime | None, since=event.occurred_at) -> int | None:
            return round((at - since).total_seconds() / 60) if at else None

        out.append(
            Recovery(
                lot=codes[old.lot_id],
                from_offer=old.code,
                to_offer=new.code if new else None,
                cancelled_at=event.occurred_at,
                minutes_to_offer=minutes(new.created_at) if new else None,
                minutes_to_booking=minutes(new.committed_at) if new else None,
                processing_ms=round((new.recorded_at - event.recorded_at).total_seconds() * 1000) if new else None,
                cost_change_fils=new.landed_cost_fils - old.landed_cost_fils if new else None,
            )
        )
    return out


def _integrity(session: Session, op_id: uuid.UUID, holds, demands) -> Integrity:
    active = [h for h in holds if h.state in ACTIVE_HOLDS]
    return Integrity(
        lots_held_twice=len(active) - len({h.lot_id for h in active}),
        slots_held_twice=len(active) - len({h.slot_id for h in active}),
        needs_over_allocated=sum(
            1 for d in demands if d.quantity and d.reserved_quantity + d.fulfilled_quantity > d.quantity
        ),
        failed_tasks=session.scalar(
            select(func.count())
            .select_from(OutboxTask)
            .where(OutboxTask.operation_id == op_id, OutboxTask.state == TaskState.FAILED)
        ),
    )
