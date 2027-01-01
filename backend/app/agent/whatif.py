"""Tries a change on paper first, so people know what it leads to before they confirm it."""

from dataclasses import dataclass, replace
from datetime import datetime

from sqlalchemy.orm import Session

from app.agent.snapshot import build_snapshot
from app.domain.enums import Role
from app.domain.reasons import Reason
from app.persistence.models import CarrierSlot, Offer, Operation, OperationPolicy
from app.planner.candidates import feasible_edges, generate
from app.planner.constraints import PlanBuilder
from app.planner.feasibility import check_match, check_trip
from app.planner.gap import Gap, smallest
from app.planner.solver import solve_exact
from app.planner.types import Edge, Finding, Snapshot

SNAPSHOT_NAMES = {"asking_price_fils": "price_fils", "max_landed_cost_fils": "max_landed_fils"}


@dataclass(frozen=True)
class Outlook:
    # The offer on the table already satisfies the change.
    fits_now: bool
    # The trip that would be offered instead, if there is one for this person.
    edge: Edge | None
    # What stands in the way of the closest trip, if there is none.
    blocked_by: tuple[Finding, ...] = ()
    # One small change by one person that would still make a trip for this person work.
    gap: Gap | None = None


def _changed(snapshot: Snapshot, offer: Offer, role: Role, slot: CarrierSlot, changes: dict) -> Snapshot:
    values = {SNAPSHOT_NAMES.get(k, k): v for k, v in changes.items()}
    if role == Role.SUPPLIER:
        lots = (replace(x, **values) if x.id == str(offer.lot_id) else x for x in snapshot.lots)
        return replace(snapshot, lots=tuple(lots))
    if role == Role.RECIPIENT:
        if "quantity" in values:
            wanted = values.pop("quantity")
            values |= {"requested": wanted, "remaining": wanted}
        demands = (replace(x, **values) if x.id == str(offer.demand_id) else x for x in snapshot.demands)
        return replace(snapshot, demands=tuple(demands))

    def moved(x):
        # A late vehicle is late for every trip it could have made at that time.
        late = x.vehicle == slot.vehicle.code and x.loading_start == slot.loading_start
        if late and "loading_start" in values:
            x = replace(x, loading_start=values["loading_start"])
        if x.id == str(slot.id) and "quote_fils" in values:
            x = replace(x, quote_fils=values["quote_fils"])
        return x

    return replace(snapshot, slots=tuple(map(moved, snapshot.slots)))


def _still_fits(snapshot: Snapshot, offer: Offer) -> bool:
    """Judged as if it were being offered again, so time that has passed since does not count against it."""
    policy = replace(snapshot.policy, min_decision_minutes=0)
    then = replace(snapshot, policy=policy, now=offer.created_at.astimezone(snapshot.now.tzinfo))
    lot = next(x for x in then.lots if x.id == str(offer.lot_id))
    demand = next(x for x in then.demands if x.id == str(offer.demand_id))
    slot = next(x for x in then.slots if x.id == str(offer.slot_id))
    if check_match(lot, demand):
        return False
    _, edge = check_trip(then, lot, demand, slot)
    return edge is not None and (edge.landed_fils, edge.pickup_start, edge.delivery_end, edge.quantity) == (
        offer.landed_cost_fils,
        offer.pickup_start,
        offer.delivery_end,
        offer.quantity,
    )


def try_out(
    session: Session,
    op: Operation,
    policy: OperationPolicy,
    now: datetime,
    offer: Offer,
    role: Role,
    changes: dict,
) -> Outlook:
    before = build_snapshot(session, op, policy, now, without_offer=offer)
    slot = session.get(CarrierSlot, offer.slot_id)
    after = _changed(before, offer, role, slot, changes)
    if _still_fits(after, offer):
        return Outlook(True, None)
    # A change that someone asks for does not use up one of the tries for this lot.
    lot_id, demand_id = str(offer.lot_id), str(offer.demand_id)
    lots = (replace(x, attempts=max(0, x.attempts - 1)) if x.id == lot_id else x for x in after.lots)
    after = replace(after, lots=tuple(lots))

    candidates = generate(after)
    result = solve_exact(after, feasible_edges(candidates), time_limit_s=0.5)
    same_van = {x.id for x in after.slots if x.vehicle == slot.vehicle.code}
    mine = {
        Role.SUPPLIER: lambda x: x.lot_id == lot_id,
        Role.RECIPIENT: lambda x: x.demand_id == demand_id,
        Role.CARRIER: lambda x: x.slot_id in same_van,
    }[role]
    edge = next(filter(mine, result.edges), None)
    if edge is not None:
        return Outlook(False, edge)
    near = smallest(after, candidates, result, lot_id)
    gap = near[0] if near and mine(near[0].edge) else None
    if clashing := next((c.edge for c in candidates if c.edge and mine(c)), None):
        code = PlanBuilder(after).blocker(clashing) or Reason.VEHICLE_CONFLICT
        return Outlook(False, None, (Finding(code, "It clashes with another trip or the budget"),), gap)
    near = [c for c in candidates if c.lot_id == lot_id and mine(c) and c.findings]
    near = [c for c in near if all(f.code != Reason.TYPE_MISMATCH for f in c.findings)]
    closest = min(near, key=lambda c: len(c.findings), default=None)
    return Outlook(False, None, closest.findings if closest else (), gap)
