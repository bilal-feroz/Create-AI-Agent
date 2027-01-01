"""Many evenings with random drop-outs: the same rules, and no better than what is possible."""

import random

import pytest

from app.fixtures.scenarios import DATA
from app.fixtures.snapshots import full_hall, venue_snapshot
from app.planner.candidates import feasible_edges, generate
from app.planner.evenings import drop_outs, many
from app.planner.solver import solve_exact
from tests.test_scenarios import PLACED


@pytest.fixture(scope="module")
def halls():
    return many(full_hall, range(25), seed=3, chance=0.25)


def test_nothing_it_plans_breaks_a_rule(halls):
    assert sum(e.broken_rules for e in halls) == 0
    assert sum(e.plans for e in halls) > len(halls)


def test_planning_again_never_costs_weight_and_never_beats_knowing_the_future(halls):
    for e in halls:
        assert e.plan_once_g <= e.agent_g <= e.foresight_g <= e.planned_g
    assert any(e.agent_g > e.plan_once_g for e in halls)


def test_an_evening_without_trouble_goes_as_planned():
    for e in many(full_hall, range(5), seed=1, chance=0):
        assert e.dropped_out == e.trips_broken == 0
        assert e.plan_once_g == e.agent_g == e.foresight_g == e.planned_g


def test_the_same_numbers_give_the_same_evenings(halls):
    assert many(full_hall, range(20, 25), seed=3, chance=0.25) == halls[20:]
    assert many(full_hall, range(20, 25), seed=4, chance=0.25) != halls[20:]


def test_a_higher_chance_brings_the_same_trouble_and_more():
    hall = full_hall(1)
    few, more = (drop_outs(hall, random.Random(9), chance) for chance in (0.2, 0.6))
    assert set(few) < set(more)


@pytest.mark.parametrize("key", list(DATA))
def test_the_venues_start_with_the_plan_the_agent_really_makes(key):
    start = venue_snapshot(DATA[key])
    plan = solve_exact(start, feasible_edges(generate(start)))
    assert {e.lot_code for e in plan.edges} == set(PLACED[key])
