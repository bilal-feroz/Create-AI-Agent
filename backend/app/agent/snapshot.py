"""Read the current operation into an immutable planner snapshot."""

from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.enums import ACTIVE_HOLDS, DemandState, HoldState, LotState, OfferState, SlotState
from app.persistence.models import (
    Acceptance,
    CarrierSlot,
    Demand,
    Gate,
    Hold,
    MaterialLot,
    Offer,
    Operation,
    OperationPolicy,
    RouteAssumption,
)
from app.planner.types import (
    DemandSnap,
    Dims,
    GateSnap,
    LockedUse,
    LotSnap,
    PolicySnap,
    RouteSnap,
    SlotSnap,
    Snapshot,
)

# Lots still at the venue. The planner leaves a lot alone while a trip holds it.
ON_THE_FLOOR = (
    LotState.REVIEW_REQUIRED,
    LotState.EXCLUDED,
    LotState.ELIGIBLE_AVAILABLE,
    LotState.HELD,
    LotState.RESERVED,
)


def policy_snap(p: OperationPolicy) -> PolicySnap:
    return PolicySnap(
        version=p.version,
        allowed_categories=tuple(p.allowed_categories),
        clearance_buffer_minutes=p.clearance_buffer_minutes,
        offer_ttl_minutes=p.offer_ttl_minutes,
        min_notice_minutes=p.min_notice_minutes,
        min_decision_minutes=p.min_decision_minutes,
        max_offer_attempts=p.max_offer_attempts,
        operation_budget_fils=p.operation_budget_fils,
        auto_authority_fils=p.auto_authority_fils,
        transaction_cap_fils=p.transaction_cap_fils,
    )


def lot_snap(lot: MaterialLot, local, *, confirmed: bool) -> LotSnap:
    sides = (lot.length_mm, lot.width_mm, lot.height_mm)
    return LotSnap(
        id=str(lot.id),
        code=lot.code,
        supplier_org_id=str(lot.supplier_org_id),
        category=lot.category,
        material=lot.material,
        quantity=lot.quantity,
        unit_mass_g=lot.unit_mass_g,
        dims=Dims(*sides) if all(sides) else None,
        packed_volume_l=lot.packed_volume_l,
        max_packed_length_mm=lot.max_packed_length_mm,
        condition=lot.condition,
        gate=lot.gate_code,
        ready_from=local(lot.ready_from),
        available_until=local(lot.available_until),
        price_fils=lot.asking_price_fils,
        release_confirmed=lot.release_confirmed,
        nonstructural=lot.nonstructural_attested,
        nonhazardous=lot.nonhazardous_attested,
        powered=lot.powered,
        branding=lot.branding,
        brand_release=lot.brand_release_confirmed,
        confirmed=confirmed,
        attempts=lot.offer_attempts,
    )


def _demand_snap(d: Demand, local, given_back: int) -> DemandSnap:
    return DemandSnap(
        id=str(d.id),
        code=d.code,
        recipient_org_id=str(d.recipient_org_id),
        category=d.category,
        materials=tuple(d.materials),
        requested=d.quantity,
        remaining=d.quantity - d.reserved_quantity - d.fulfilled_quantity + given_back,
        dims=Dims(d.length_mm, d.width_mm, d.height_mm),
        tolerance=Dims(d.tol_length_mm, d.tol_width_mm, d.tol_height_mm),
        conditions=tuple(d.conditions),
        location=d.location,
        receive_from=local(d.receive_from),
        receive_until=local(d.receive_until),
        max_landed_fils=d.max_landed_cost_fils,
        handling_confirmed=d.handling_confirmed,
        verified=d.state == DemandState.VERIFIED_OPEN,
    )


def _slot_snap(s: CarrierSlot, local) -> SlotSnap:
    return SlotSnap(
        id=str(s.id),
        code=s.code,
        carrier_org_id=str(s.carrier_org_id),
        vehicle=s.vehicle.code,
        block_start=local(s.block_start),
        block_end=local(s.block_end),
        gate=s.gate_code,
        destinations=tuple(s.destinations),
        loading_start=local(s.loading_start),
        loading_minutes=s.loading_minutes,
        unloading_minutes=s.unloading_minutes,
        max_weight_g=s.max_weight_g,
        max_volume_l=s.max_volume_l,
        max_length_mm=s.max_length_mm,
        quote_fils=s.quote_fils,
        quote_expires_at=local(s.quote_expires_at),
        confirmed=s.state == SlotState.CONFIRMED,
    )


def build_snapshot(
    session: Session,
    op: Operation,
    policy: OperationPolicy,
    now: datetime,
    *,
    without_offer: Offer | None = None,
) -> Snapshot:
    """without_offer gives back what that offer holds, to re-check it as if it were new."""
    tz = ZoneInfo(op.timezone)

    def local(value: datetime | None) -> datetime | None:
        return value.astimezone(tz) if value else None

    def rows(model, *where):
        return session.scalars(select(model).where(model.operation_id == op.id, *where)).all()

    locked, settled = [], 0
    for hold, offer, slot in session.execute(
        select(Hold, Offer, CarrierSlot)
        .join(Offer, Offer.id == Hold.offer_id)
        .join(CarrierSlot, CarrierSlot.id == Hold.slot_id)
        .where(Hold.operation_id == op.id)
    ):
        if without_offer is not None and hold.offer_id == without_offer.id:
            continue
        if hold.state in ACTIVE_HOLDS:
            locked.append(
                LockedUse(
                    lot_id=str(hold.lot_id),
                    demand_id=str(hold.demand_id),
                    slot_id=str(hold.slot_id),
                    quantity=hold.quantity,
                    vehicle=slot.vehicle.code,
                    block_start=local(hold.block_start),
                    block_end=local(hold.block_end),
                    gate=slot.gate_code,
                    pickup_start=local(offer.pickup_start),
                    pickup_end=local(offer.pickup_end),
                    cost_fils=hold.cost_fils,
                )
            )
        elif hold.state == HoldState.RELEASED_ON_COMPLETION:
            settled += hold.cost_fils
        elif offer.state == OfferState.CANCELLED_PRE_PICKUP:
            settled += policy.cancellation_fee_fils

    turned_down = session.execute(
        select(Offer.lot_id, Offer.demand_id)
        .join(Acceptance, Acceptance.offer_id == Offer.id)
        .where(
            Offer.operation_id == op.id,
            Acceptance.decision == "decline",
            Acceptance.role.in_(("recipient", "reviewer")),
        )
    )
    lots = [x for x in rows(MaterialLot) if x.state in ON_THE_FLOOR]

    def given_back(demand: Demand) -> int:
        same = without_offer is not None and demand.id == without_offer.demand_id
        return without_offer.quantity if same else 0

    return Snapshot(
        operation_id=str(op.id),
        version=op.snapshot_version,
        now=local(now),
        deadline=local(op.clearance_deadline),
        policy=policy_snap(policy),
        gates=tuple(
            GateSnap(g.code, local(g.opens_at), local(g.closes_at), g.capacity)
            for g in sorted(rows(Gate), key=lambda g: g.code)
        ),
        routes=tuple(
            RouteSnap(r.gate_code, r.destination, r.travel_minutes)
            for r in sorted(rows(RouteAssumption), key=lambda r: (r.gate_code, r.destination))
        ),
        lots=tuple(
            lot_snap(x, local, confirmed=x.confirmed_at is not None) for x in sorted(lots, key=lambda x: x.code)
        ),
        demands=tuple(
            _demand_snap(d, local, given_back(d))
            for d in sorted(rows(Demand, Demand.state != DemandState.DRAFT), key=lambda d: d.code)
        ),
        slots=tuple(
            _slot_snap(s, local)
            for s in sorted(rows(CarrierSlot, CarrierSlot.state != SlotState.DRAFT), key=lambda s: s.code)
        ),
        locked=tuple(sorted(locked, key=lambda u: u.lot_id)),
        blocked_pairs=frozenset((str(a), str(b)) for a, b in turned_down),
        settled_fils=settled,
    )
