"""AT03: the canonical plan, and why the other matches were refused."""

from dataclasses import replace

from app.domain.reasons import Reason
from app.fixtures.canonical import at
from app.fixtures.snapshots import canonical_snapshot
from app.planner.candidates import feasible_edges, generate
from app.planner.solver import OPTIMAL, solve_exact
from app.planner.types import LockedUse
from app.planner.validate import violations


def plan(snapshot):
    edges = feasible_edges(generate(snapshot))
    result = solve_exact(snapshot, edges)
    assert violations(snapshot, result.edges) == []
    return edges, result


def test_initial_plan_places_three_lots():
    snapshot = canonical_snapshot()
    edges, result = plan(snapshot)
    assert {e.key for e in edges} == {
        ("P", "A", "V1-A"),
        ("P", "B", "V1-B"),
        ("S", "C", "V2-C"),
        ("T", "D", "V3-D"),
    }
    assert [e.key for e in result.edges] == [("P", "A", "V1-A"), ("S", "C", "V2-C"), ("T", "D", "V3-D")]
    assert result.status == OPTIMAL
    assert result.objective.mass_g == 156_000
    assert result.objective.cost_fils == 43_000


def test_counter_is_refused_with_the_measured_difference():
    candidates = generate(canonical_snapshot())
    counter = next(c for c in candidates if c.lot_code == "C" and c.demand_code == "E")
    (finding,) = counter.findings
    assert finding.code == Reason.DIMENSION_OUT_OF_TOLERANCE
    assert (finding.measured, finding.limit) == (1500, [950, 1050])


def test_powered_branded_sign_is_excluded():
    candidates = [c for c in generate(canonical_snapshot()) if c.lot_code == "X"]
    assert len(candidates) == 1 and candidates[0].demand_id is None
    codes = {f.code for f in candidates[0].findings}
    assert {
        Reason.UNSAFE_CATEGORY,
        Reason.BRAND_CONSENT_MISSING,
        Reason.UNCONFIRMED_FACTS,
        Reason.RELEASE_MISSING,
    } <= codes


def test_replan_after_cancellation_picks_b_and_leaves_other_work_alone():
    before = canonical_snapshot()
    _, first = plan(before)
    locked = tuple(
        LockedUse(
            e.lot_id,
            e.slot_id,
            e.vehicle,
            e.block_start,
            e.block_end,
            e.gate,
            e.pickup_start,
            e.pickup_end,
            e.landed_fils,
        )
        for e in first.edges
        if e.lot_code != "P"
    )
    filled = {e.demand_id for e in first.edges if e.lot_code != "P"}
    after = replace(
        before,
        now=at("18:35"),
        locked=locked,
        demands=tuple(
            replace(d, remaining=0 if d.id in filled else d.remaining, verified=d.code != "A")
            for d in before.demands
        ),
    )
    _, second = plan(after)
    (edge,) = second.edges
    assert edge.key == ("P", "B", "V1-B")
    assert edge.landed_fils == 21_500
    assert edge.expires_at == at("18:50")


def test_same_van_cannot_serve_both_recipients():
    snapshot = canonical_snapshot()
    twin = replace(snapshot.lots[0], id="lot-P2", code="P2")
    _, result = plan(replace(snapshot, lots=(*snapshot.lots, twin)))
    assert sum(e.vehicle == "V1" for e in result.edges) == 1
