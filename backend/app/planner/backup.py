"""What to do if one side of a booked trip drops out, worked out while everything still goes well.

It uses the same search the agent uses when something really breaks, so the answer is a forecast, not a guess.
"""

from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from app.domain.reasons import Reason
from app.planner.candidates import closest, feasible_edges, generate
from app.planner.feasibility import last_call, minutes
from app.planner.solver import solve_exact
from app.planner.types import Candidate, Edge, LockedUse, Snapshot


class Failure(StrEnum):
    BUYER = "buyer"
    VEHICLE = "vehicle"


@dataclass(frozen=True, slots=True)
class Backup:
    lot_id: str
    failure: Failure
    # The trip the agent would offer instead. None means that the lot would be stranded.
    edge: Edge | None
    # After this moment the other trip cannot be agreed in time.
    usable_until: datetime | None = None
    # The nearest other trip and why it does not work. None when there is no other buyer or vehicle at all.
    nearest: Candidate | None = None


def after(snapshot: Snapshot, trip: LockedUse, failure: Failure) -> Snapshot:
    """The same evening without this trip. Whoever dropped out is not asked again."""
    demands, slots = snapshot.demands, snapshot.slots
    if failure == Failure.BUYER:
        demands = tuple(replace(d, verified=False) if d.id == trip.demand_id else d for d in demands)
    else:
        # The whole vehicle, not only this run. Its other booked runs are kept: nobody has cancelled those.
        slots = tuple(replace(s, confirmed=False) if s.vehicle == trip.vehicle else s for s in slots)
    demands = tuple(
        replace(d, remaining=d.remaining + trip.quantity) if d.id == trip.demand_id else d for d in demands
    )
    locked = tuple(u for u in snapshot.locked if u.lot_id != trip.lot_id)
    return replace(snapshot, demands=demands, slots=slots, locked=locked)


def find(snapshot: Snapshot, trip: LockedUse, failure: Failure) -> Backup:
    broken = after(snapshot, trip, failure)
    candidates = generate(broken)
    plan = solve_exact(broken, feasible_edges(candidates), time_limit_s=0.2)
    edge = next((e for e in plan.edges if e.lot_id == trip.lot_id), None)
    if edge is None:
        open_ = [c for c in candidates if all(f.code != Reason.NO_VERIFIED_DEMAND for f in c.findings)]
        runs = {s.id for s in broken.slots if s.confirmed}
        others = [c for c in open_ if failure == Failure.BUYER or c.slot_id in runs]
        return Backup(trip.lot_id, failure, None, nearest=closest(others, trip.lot_id))
    lot = next(x for x in broken.lots if x.id == edge.lot_id)
    slot = next(x for x in broken.slots if x.id == edge.slot_id)
    until = last_call(broken.policy, lot, slot) - minutes(broken.policy.min_decision_minutes)
    return Backup(trip.lot_id, failure, edge, until)


def find_all(snapshot: Snapshot) -> list[Backup]:
    """For every trip that has not left yet, and for each side that could drop out."""
    here = {x.id for x in snapshot.lots}
    return [
        find(snapshot, trip, failure) for trip in snapshot.locked if trip.lot_id in here for failure in Failure
    ]
