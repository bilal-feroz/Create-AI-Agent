"""Limits that apply across a whole plan: demand, vehicles, gate capacity and budget."""

from collections.abc import Iterable
from datetime import datetime

from app.domain.reasons import Reason
from app.planner.types import Edge, LockedUse, Snapshot


def overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    return a_start < b_end and b_start < a_end


def peak(windows: Iterable[tuple[datetime, datetime]]) -> int:
    """Most windows open at the same moment."""
    items = list(windows)
    return max((sum(s <= start < e for s, e in items) for start, _ in items), default=0)


class PlanBuilder:
    """Tracks what a partial plan has used, on top of already locked commitments."""

    def __init__(self, snapshot: Snapshot):
        self.remaining = {d.id: d.remaining for d in snapshot.demands}
        self.budget = snapshot.policy.operation_budget_fils - snapshot.exposure_fils
        self.capacity = {g.code: g.capacity for g in snapshot.gates}
        self.uses: list[Edge | LockedUse] = list(snapshot.locked)
        self.edges: list[Edge] = []

    def blocker(self, edge: Edge) -> Reason | None:
        """Why this edge cannot join the plan, or None if it can."""
        if any(u.lot_id == edge.lot_id for u in self.uses):
            return Reason.SLOT_UNAVAILABLE
        if edge.quantity > self.remaining[edge.demand_id]:
            return Reason.LOT_TOO_LARGE
        if edge.landed_fils > self.budget:
            return Reason.COST_CAP
        for use in self.uses:
            if use.slot_id == edge.slot_id:
                return Reason.SLOT_UNAVAILABLE
            if use.vehicle == edge.vehicle and overlaps(
                use.block_start, use.block_end, edge.block_start, edge.block_end
            ):
                return Reason.VEHICLE_CONFLICT
        loading = [(u.pickup_start, u.pickup_end) for u in self.uses if u.gate == edge.gate]
        if peak([*loading, (edge.pickup_start, edge.pickup_end)]) > self.capacity[edge.gate]:
            return Reason.GATE_NOT_AUTHORIZED
        return None

    def add(self, edge: Edge) -> None:
        self.remaining[edge.demand_id] -= edge.quantity
        self.budget -= edge.landed_fils
        self.uses.append(edge)
        self.edges.append(edge)

    def pop(self) -> None:
        edge = self.edges.pop()
        self.uses.pop()
        self.remaining[edge.demand_id] += edge.quantity
        self.budget += edge.landed_fils
