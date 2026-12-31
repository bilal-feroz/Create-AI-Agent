"""AT04: the exact solver against the greedy baseline and a brute-force oracle."""

from dataclasses import replace
from itertools import product

import pytest

from app.fixtures.snapshots import contention_snapshot, random_snapshot
from app.planner.candidates import feasible_edges, generate
from app.planner.greedy import solve_greedy
from app.planner.objective import better, evaluate
from app.planner.solver import NOT_PROVEN, OPTIMAL, solve_exact
from app.planner.validate import violations


def oracle(snapshot, edges):
    """Try every combination and keep the best one the independent validator accepts."""
    by_lot = {}
    for e in edges:
        by_lot.setdefault(e.lot_code, [None]).append(e)
    best_edges = ()
    best = evaluate(snapshot, best_edges)
    for combo in product(*by_lot.values()):
        chosen = tuple(e for e in combo if e)
        score = evaluate(snapshot, chosen)
        if better(score, chosen, best, best_edges) and not violations(snapshot, chosen):
            best, best_edges = score, chosen
    return best


def test_contention_exact_beats_greedy():
    snapshot = contention_snapshot()
    edges = feasible_edges(generate(snapshot))
    assert {(e.lot_code, e.slot_code): e.landed_fils for e in edges} == {
        ("L01", "X"): 5_000,
        ("L01", "Y"): 6_000,
        ("L02", "X"): 10_000,
    }
    greedy, exact = solve_greedy(snapshot, edges), solve_exact(snapshot, edges)
    assert greedy.objective.mass_g == 20_000
    assert (exact.objective.mass_g, exact.objective.cost_fils) == (100_000, 16_000)
    assert violations(snapshot, greedy.edges) == violations(snapshot, exact.edges) == []


@pytest.mark.parametrize("seed", range(40))
def test_exact_matches_brute_force(seed):
    snapshot = random_snapshot(seed)
    edges = feasible_edges(generate(snapshot))
    exact, greedy = solve_exact(snapshot, edges), solve_greedy(snapshot, edges)
    assert exact.status == OPTIMAL
    assert violations(snapshot, exact.edges) == []
    assert violations(snapshot, greedy.edges) == []
    assert exact.objective == oracle(snapshot, edges)
    assert exact.objective.mass_g >= greedy.objective.mass_g


def test_result_does_not_depend_on_input_order():
    snapshot = random_snapshot(7)
    edges = feasible_edges(generate(snapshot))
    flipped = replace(snapshot, lots=snapshot.lots[::-1], slots=snapshot.slots[::-1])
    assert solve_exact(snapshot, edges).edges == solve_exact(flipped, edges[::-1]).edges


def test_timeout_is_reported_and_still_feasible(monkeypatch):
    snapshot = contention_snapshot()
    edges = feasible_edges(generate(snapshot))
    ticks = iter(range(10_000))
    monkeypatch.setattr("app.planner.solver.time.perf_counter", lambda: next(ticks))
    many = replace(
        snapshot,
        lots=tuple(replace(snapshot.lots[0], id=f"l{i}", code=f"L{i:02}") for i in range(9)),
        demands=tuple(replace(snapshot.demands[0], id=f"d{i}", code=f"D{i:02}") for i in range(9)),
        slots=tuple(
            replace(s, id=f"{s.id}{i}", code=f"{s.code}{i}", vehicle=f"{s.code}{i}")
            for s in snapshot.slots
            for i in range(3)
        ),
    )
    edges = feasible_edges(generate(many))
    result = solve_exact(many, edges, time_limit_s=0)
    assert result.status == NOT_PROVEN
    assert violations(many, result.edges) == []


def test_validator_rejects_tampered_and_double_booked_plans():
    snapshot = contention_snapshot()
    edges = feasible_edges(generate(snapshot))
    on_x = [e for e in edges if e.slot_code == "X"]
    assert any("slot" in v for v in violations(snapshot, on_x))
    cheaper = replace(edges[0], lot_price_fils=1)
    assert any("terms" in v for v in violations(snapshot, [cheaper]))
