"""Independent check of a finished plan.

Written from the constraints, not from the solver, so a solver bug cannot approve itself.
"""

from collections import Counter
from collections.abc import Sequence
from itertools import combinations

from app.planner.feasibility import check_lot, check_match, check_trip
from app.planner.types import Edge, Snapshot


def violations(snapshot: Snapshot, edges: Sequence[Edge]) -> list[str]:
    out: list[str] = []
    lots = {x.id: x for x in snapshot.lots}
    demands = {x.id: x for x in snapshot.demands}
    slots = {x.id: x for x in snapshot.slots}

    for edge in edges:
        lot, demand, slot = lots.get(edge.lot_id), demands.get(edge.demand_id), slots.get(edge.slot_id)
        if not (lot and demand and slot):
            out.append(f"{edge.key}: refers to a record outside the snapshot")
            continue
        findings = check_lot(lot, snapshot.policy) or check_match(lot, demand)
        rebuilt = None
        if not findings:
            findings, rebuilt = check_trip(snapshot, lot, demand, slot)
        out += [f"{edge.key}: {f.code} {f.message}" for f in findings]
        if rebuilt is not None and rebuilt != edge:
            out.append(f"{edge.key}: terms do not match the source records")

    uses = [*snapshot.locked, *edges]
    for label, counts in (
        ("lot", Counter(u.lot_id for u in uses)),
        ("slot", Counter(u.slot_id for u in uses)),
    ):
        out += [f"{label} {key} used {n} times" for key, n in counts.items() if n > 1]

    placed: Counter[str] = Counter()
    for edge in edges:
        placed[edge.demand_id] += edge.quantity
    for demand_id, quantity in placed.items():
        demand = demands.get(demand_id)
        if demand and quantity > demand.remaining:
            out.append(f"demand {demand.code}: {quantity} placed, only {demand.remaining} needed")

    for a, b in combinations(uses, 2):
        if a.vehicle == b.vehicle and max(a.block_start, b.block_start) < min(a.block_end, b.block_end):
            out.append(f"vehicle {a.vehicle} booked twice for overlapping times")

    for gate in snapshot.gates:
        at_gate = [u for u in uses if u.gate == gate.code]
        for use in at_gate:
            together = sum(o.pickup_start <= use.pickup_start < o.pickup_end for o in at_gate)
            if together > gate.capacity:
                out.append(f"gate {gate.code}: {together} vehicles at once, capacity {gate.capacity}")

    total = snapshot.exposure_fils + sum(e.landed_fils for e in edges)
    # A plan that adds nothing is fine even if the budget was later cut below what is committed.
    if edges and total > snapshot.policy.operation_budget_fils:
        out.append(f"budget exceeded: {total} of {snapshot.policy.operation_budget_fils} fils")
    return out
