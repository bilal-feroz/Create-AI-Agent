"""One evening many times over, with buyers and vehicles that drop out at random.

Only planning is measured. Nobody here is real, nothing is stored and no model is asked. The chance to drop out is
chosen by whoever asks and is not an estimate of how often people really do. Everyone who has not dropped out says
yes to what they are offered.
"""

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from app.planner.candidates import feasible_edges, generate
from app.planner.feasibility import latest_egress
from app.planner.greedy import solve_greedy
from app.planner.solver import solve_exact
from app.planner.types import Edge, PlanResult, Snapshot
from app.planner.validate import violations

Solve = Callable[[Snapshot, Sequence[Edge]], PlanResult]
MAX_STEPS = 400


@dataclass(frozen=True, slots=True)
class DropOut:
    at: datetime
    demand_id: str | None = None
    vehicle: str | None = None

    def breaks(self, trip: Edge) -> bool:
        """A load that has left the hall cannot be cancelled any more."""
        mine = trip.demand_id == self.demand_id or trip.vehicle == self.vehicle
        return mine and trip.pickup_end > self.at


@dataclass(slots=True)
class Outcome:
    mass_g: int
    plans: int = 0
    broken_rules: int = 0


@dataclass(frozen=True, slots=True)
class Evening:
    """What left the hall in time, for the same evening and the same trouble."""

    # If nobody had dropped out.
    planned_g: int
    dropped_out: int
    trips_broken: int
    plan_once_g: int
    # Always the cheapest trip that fits, lot by lot, without looking at the other lots.
    simple_g: int
    agent_g: int
    # Knows from the start who will drop out. Nobody can do better, and nobody can know it.
    foresight_g: int
    plans: int
    # Found by the check that is independent of the search. Has to be zero.
    broken_rules: int


def exact(snapshot: Snapshot, edges: Sequence[Edge]) -> PlanResult:
    """The agent's own search. Counted in steps instead of time, so every computer gets the same answer."""
    return solve_exact(snapshot, edges, time_limit_s=60, max_steps=MAX_STEPS)


def drop_outs(start: Snapshot, rng: random.Random, chance: float) -> list[DropOut]:
    """Each buyer and each vehicle on its own, at any moment before the last safe exit."""
    span = latest_egress(start) - start.now
    who = [DropOut(start.now, demand_id=d.id) for d in start.demands]
    who += [DropOut(start.now, vehicle=v) for v in sorted({s.vehicle for s in start.slots})]
    out = []
    for party in who:
        # Always two draws, so the same seed with a higher chance brings the same trouble and more.
        luck, when = rng.random(), rng.random()
        if luck < chance:
            out.append(replace(party, at=start.now + span * when))
    return sorted(out, key=lambda x: x.at)


def without(evening: Snapshot, gone: DropOut, broken: Sequence[Edge]) -> Snapshot:
    back = {d.id: sum(e.quantity for e in broken if e.demand_id == d.id) for d in evening.demands}
    lots = {e.lot_id for e in broken}
    return replace(
        evening,
        now=gone.at,
        demands=tuple(
            replace(d, verified=d.verified and d.id != gone.demand_id, remaining=d.remaining + back[d.id])
            for d in evening.demands
        ),
        slots=tuple(replace(s, confirmed=s.confirmed and s.vehicle != gone.vehicle) for s in evening.slots),
        locked=tuple(u for u in evening.locked if u.lot_id not in lots),
    )


def book(evening: Snapshot, edges: Sequence[Edge]) -> Snapshot:
    taken = {d.id: sum(e.quantity for e in edges if e.demand_id == d.id) for d in evening.demands}
    lots = {e.lot_id for e in edges}
    return replace(
        evening,
        lots=tuple(replace(x, attempts=x.attempts + (x.id in lots)) for x in evening.lots),
        demands=tuple(replace(d, remaining=d.remaining - taken[d.id]) for d in evening.demands),
        locked=(*evening.locked, *(e.locked() for e in edges)),
    )


def play(start: Snapshot, first: Sequence[Edge], trouble: Sequence[DropOut], solve: Solve | None) -> Outcome:
    """Book the first plan, then live through the evening. Without a way to solve, a broken trip stays broken."""
    evening, booked = book(start, first), list(first)
    out = Outcome(0, plans=1, broken_rules=len(violations(start, first)))
    for gone in trouble:
        broken = [e for e in booked if gone.breaks(e)]
        evening = without(evening, gone, broken)
        booked = [e for e in booked if e not in broken]
        if broken and solve:
            plan = solve(evening, feasible_edges(generate(evening)))
            out.plans += 1
            out.broken_rules += len(violations(evening, plan.edges))
            evening = book(evening, plan.edges)
            booked += plan.edges
    out.mass_g = sum(e.mass_g for e in booked)
    return out


def live_through(start: Snapshot, rng: random.Random, chance: float) -> Evening:
    options = feasible_edges(generate(start))
    first = exact(start, options)
    trouble = drop_outs(start, rng, chance)
    agent = play(start, first.edges, trouble, exact)
    lasting = [e for e in options if not any(gone.breaks(e) for gone in trouble)]
    # A search that was cut short must not look worse than a plan that is known to work.
    best = exact(start, lasting).objective.mass_g
    return Evening(
        planned_g=first.objective.mass_g,
        dropped_out=len(trouble),
        trips_broken=sum(any(gone.breaks(e) for gone in trouble) for e in first.edges),
        plan_once_g=play(start, first.edges, trouble, None).mass_g,
        simple_g=play(start, solve_greedy(start, options).edges, trouble, solve_greedy).mass_g,
        agent_g=agent.mass_g,
        foresight_g=max(best, agent.mass_g),
        plans=agent.plans,
        broken_rules=agent.broken_rules,
    )


def many(make: Callable[[int], Snapshot], numbers: Sequence[int], *, seed: int, chance: float) -> list[Evening]:
    """The same numbers, seed and chance always give the same evenings."""
    return [live_through(make(n), random.Random(seed * 1_000_003 + n), chance) for n in numbers]
