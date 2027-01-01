"""The way out of every trip, known before it breaks, and the same as what the agent then really does."""

from dataclasses import replace
from datetime import timedelta

import pytest

from app.fixtures.canonical import at
from app.fixtures.snapshots import canonical_snapshot, random_snapshot
from app.planner import backup
from app.planner.backup import Failure
from app.planner.candidates import feasible_edges, generate
from app.planner.solver import solve_exact
from app.planner.types import Snapshot
from app.planner.validate import violations


def booked(snapshot: Snapshot) -> Snapshot:
    """The evening after everybody accepted the best plan."""
    edges = solve_exact(snapshot, feasible_edges(generate(snapshot))).edges
    taken = {d.id: sum(e.quantity for e in edges if e.demand_id == d.id) for d in snapshot.demands}
    demands = tuple(replace(d, remaining=d.remaining - taken[d.id]) for d in snapshot.demands)
    return replace(snapshot, demands=demands, locked=tuple(e.locked() for e in edges))


def trip(snapshot: Snapshot, lot: str):
    return next(u for u in snapshot.locked if u.lot_id == f"lot-{lot}")


def test_the_plywood_has_a_second_buyer_and_a_second_vehicle():
    evening = booked(canonical_snapshot())
    for failure in Failure:
        found = backup.find(evening, trip(evening, "P"), failure)
        assert found.edge.key == ("P", "B", "V1-B")
        assert found.usable_until == at("18:47")


def test_a_trip_without_a_way_out_says_what_is_missing():
    evening = booked(canonical_snapshot())
    found = backup.find(evening, trip(evening, "S"), Failure.VEHICLE)
    assert found.edge is None and found.usable_until is None
    assert [f.message for f in found.blocked_by] == ["The carrier has not confirmed this slot"]


def test_the_other_trips_stay_as_they_are():
    evening = booked(canonical_snapshot())
    broken = backup.after(evening, trip(evening, "P"), Failure.BUYER)
    assert {u.lot_id for u in broken.locked} == {"lot-S", "lot-T"}
    assert broken.exposure_fils == 24_000


def test_a_way_out_works_until_the_minute_it_names_and_not_longer():
    evening = booked(canonical_snapshot())
    last = replace(evening, now=at("18:47"))
    assert backup.find(last, trip(last, "P"), Failure.BUYER).edge
    late = replace(evening, now=at("18:48"))
    assert backup.find(late, trip(late, "P"), Failure.BUYER).edge is None


@pytest.mark.parametrize("seed", range(60))
def test_every_way_out_keeps_all_the_limits(seed):
    evening = booked(random_snapshot(seed))
    for found in backup.find_all(evening):
        if found.edge is None:
            continue
        broken = backup.after(evening, next(u for u in evening.locked if u.lot_id == found.lot_id), found.failure)
        assert violations(broken, [found.edge]) == []
        assert found.usable_until >= evening.now
        last = replace(broken, now=found.usable_until)
        assert found.edge.key in {e.key for e in feasible_edges(generate(last))}
        over = replace(broken, now=found.usable_until + timedelta(minutes=1))
        assert found.edge.key not in {e.key for e in feasible_edges(generate(over))}
