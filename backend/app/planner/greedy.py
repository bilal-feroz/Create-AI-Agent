"""First-fit baseline for the benchmark. A simple synthetic baseline, not a competitor."""

import time
from collections.abc import Sequence

from app.planner.constraints import PlanBuilder
from app.planner.objective import evaluate
from app.planner.types import Edge, PlanResult, Snapshot


def solve_greedy(snapshot: Snapshot, edges: Sequence[Edge]) -> PlanResult:
    started = time.perf_counter()
    plan = PlanBuilder(snapshot)
    for lot_code in sorted({e.lot_code for e in edges}):
        options = sorted(
            (e for e in edges if e.lot_code == lot_code),
            key=lambda e: (e.landed_fils, e.delivery_end, e.key),
        )
        choice = next((e for e in options if plan.blocker(e) is None), None)
        if choice:
            plan.add(choice)
    chosen = tuple(sorted(plan.edges, key=lambda e: e.key))
    return PlanResult(
        solver="greedy_first_fit",
        status="HEURISTIC",
        edges=chosen,
        objective=evaluate(snapshot, chosen),
        runtime_ms=(time.perf_counter() - started) * 1000,
        explored=len(edges),
    )
