"""Exact plan search: branch over lots, prune on reachable mass, stop at a time limit."""

import time
from collections.abc import Sequence

from app.planner.constraints import PlanBuilder
from app.planner.greedy import solve_greedy
from app.planner.objective import better, evaluate
from app.planner.types import Edge, PlanResult, Snapshot

OPTIMAL = "OPTIMAL"
NOT_PROVEN = "FEASIBLE_NOT_PROVEN_OPTIMAL"


def solve_exact(
    snapshot: Snapshot,
    edges: Sequence[Edge],
    *,
    time_limit_s: float = 2.0,
    candidate_warning: int = 2000,
) -> PlanResult:
    started = time.perf_counter()
    # Starting from the greedy plan means a timeout can never return something worse than it.
    seed = solve_greedy(snapshot, edges)
    best_edges, best = seed.edges, seed.objective

    by_lot: dict[str, list[Edge]] = {}
    for edge in edges:
        by_lot.setdefault(edge.lot_code, []).append(edge)
    lots = sorted(by_lot, key=lambda code: (-by_lot[code][0].mass_g, code))
    options = [sorted(by_lot[code], key=lambda e: (e.landed_fils, e.key)) for code in lots]
    reachable = [0] * (len(lots) + 1)
    for i in range(len(lots) - 1, -1, -1):
        reachable[i] = reachable[i + 1] + max(e.mass_g for e in options[i])

    plan = PlanBuilder(snapshot)
    explored = 0
    timed_out = False

    def search(i: int, mass: int) -> None:
        nonlocal best, best_edges, explored, timed_out
        explored += 1
        if explored % 512 == 0 and time.perf_counter() - started > time_limit_s:
            timed_out = True
        if timed_out or mass + reachable[i] < best.mass_g:
            return
        if i == len(lots):
            score = evaluate(snapshot, plan.edges)
            if better(score, plan.edges, best, best_edges):
                best, best_edges = score, tuple(plan.edges)
            return
        for edge in options[i]:
            if plan.blocker(edge) is None:
                plan.add(edge)
                search(i + 1, mass + edge.mass_g)
                plan.pop()
        search(i + 1, mass)

    search(0, 0)
    warnings = []
    if len(edges) > candidate_warning:
        warnings.append(f"{len(edges)} candidate trips is above {candidate_warning}; narrow the operation")
    return PlanResult(
        solver="exact_branch_and_bound",
        status=NOT_PROVEN if timed_out else OPTIMAL,
        edges=tuple(sorted(best_edges, key=lambda e: e.key)),
        objective=best,
        runtime_ms=(time.perf_counter() - started) * 1000,
        explored=explored,
        warnings=tuple(warnings),
    )
