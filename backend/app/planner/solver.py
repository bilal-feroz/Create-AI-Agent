"""Exact plan search: one lot after the other, heaviest first, with three reasons to leave a branch early.

1. Even if every vehicle run and every need could be used freely, the rest cannot catch up with the best plan.
2. The same runs and needs are left as in a branch seen before, and that branch got here at least as well.
3. Nothing but the cost can still differ, and it is already higher.
"""

import time
from collections.abc import Sequence
from dataclasses import dataclass

from app.planner.constraints import PlanBuilder, overlaps, peak
from app.planner.greedy import solve_greedy
from app.planner.objective import evaluate
from app.planner.types import Edge, PlanResult, Snapshot

OPTIMAL = "OPTIMAL"
NOT_PROVEN = "FEASIBLE_NOT_PROVEN_OPTIMAL"
NO_TRIP = 1 << 30


class _TimeUp(Exception):
    pass


@dataclass(frozen=True, slots=True)
class _Option:
    edge: Edge
    need: int
    run: int
    # Every run that cannot be used any more once this one is.
    closes: int


def _heaviest(masses: Sequence[int], choices: Sequence[int]) -> int:
    """The most mass that fits when each lot needs one place of its own. Heaviest first is best for this."""
    taken: dict[int, int] = {}

    def seat(lot: int, tried: list[int]) -> bool:
        free = choices[lot] & ~tried[0]
        while free:
            place = free & -free
            tried[0] |= place
            if place not in taken or seat(taken[place], tried):
                taken[place] = lot
                return True
            free = choices[lot] & ~tried[0]
        return False

    return sum(mass for lot, mass in enumerate(masses) if choices[lot] and seat(lot, [0]))


class _Search:
    def __init__(self, snapshot: Snapshot, edges: Sequence[Edge], stop_at: float, max_steps: int | None):
        self.stop_at, self.max_steps = stop_at, max_steps
        base = PlanBuilder(snapshot)
        usable = [e for e in edges if base.blocker(e) is None]
        by_lot: dict[str, list[Edge]] = {}
        for e in usable:
            by_lot.setdefault(e.lot_code, []).append(e)
        lots = sorted(by_lot, key=lambda code: (-by_lot[code][0].mass_g, code))
        needs = sorted({e.demand_id for e in usable})
        runs = {e.slot_id: e for e in sorted(usable, key=lambda e: e.slot_id)}
        bit = {slot: 1 << i for i, slot in enumerate(runs)}
        closes = {
            a.slot_id: sum(
                bit[b.slot_id]
                for b in runs.values()
                if a.slot_id == b.slot_id
                or (a.vehicle == b.vehicle and overlaps(a.block_start, a.block_end, b.block_start, b.block_end))
            )
            for a in runs.values()
        }
        self.options = [
            [
                _Option(e, needs.index(e.demand_id), bit[e.slot_id], closes[e.slot_id])
                for e in sorted(by_lot[code], key=lambda e: (e.landed_fils, e.key))
            ]
            for code in lots
        ]
        self.mass = [options[0].edge.mass_g for options in self.options]
        self.pieces = [options[0].edge.quantity for options in self.options]
        self.price = [options[0].edge.lot_price_fils for options in self.options]
        self.quotes = sorted(((bit[s], e.carrier_quote_fils) for s, e in runs.items()), key=lambda x: x[1])
        self.count = len(lots)
        self.left = [base.remaining[need] for need in needs]
        self.budget = base.budget
        # What the lots from here on could still use.
        self.runs_later = [0] * (self.count + 1)
        self.needs_later: list[list[int]] = [[] for _ in range(self.count + 1)]
        self.rest_mass = [0] * (self.count + 1)
        self.rest_cost = [0] * (self.count + 1)
        self.sums = [[1] * len(needs) for _ in range(self.count + 1)]
        for i in reversed(range(self.count)):
            options = self.options[i]
            self.runs_later[i] = self.runs_later[i + 1]
            for o in options:
                self.runs_later[i] |= o.run
            self.needs_later[i] = sorted({*self.needs_later[i + 1], *(o.need for o in options)})
            self.rest_mass[i] = self.rest_mass[i + 1] + self.mass[i]
            self.rest_cost[i] = self.rest_cost[i + 1] + options[0].edge.landed_fils
            # One bit for every number of pieces these lots could bring to a need together.
            later = self.sums[i + 1]
            goes_to = {o.need for o in options}
            self.sums[i] = [s | s << self.pieces[i] if n in goes_to else s for n, s in enumerate(later)]
        # A gate only has to be watched if more vehicles could be there at once than it has room for.
        self.windows = {
            gate: [(u.pickup_start, u.pickup_end) for u in base.uses if u.gate == gate] for gate in base.capacity
        }
        self.capacity = base.capacity
        self.busy = {
            gate
            for gate, windows in self.windows.items()
            if peak([*windows, *((e.pickup_start, e.pickup_end) for e in runs.values() if e.gate == gate)])
            > base.capacity[gate]
        }
        self.chosen: list[Edge] = []
        self.weighed: dict[tuple, list[tuple[int, int]]] = {}
        self.seen: dict[tuple, list[tuple]] = {}
        self.explored = 0
        self.best: tuple = ()
        self.best_edges: tuple[Edge, ...] = ()

    def start_from(self, edges: Sequence[Edge], filled: int) -> None:
        self.best_edges = tuple(edges)
        cost = sum(e.landed_fils for e in edges)
        slack = min((e.slack_minutes for e in edges), default=0)
        self.best = (sum(e.mass_g for e in edges), filled, -cost, slack)

    def reachable(self, i: int, closed: int) -> int:
        """An upper limit for the lots from i on: as if only the runs, and then as if only the needs, mattered."""
        by_run, wants = [], []
        for j in range(i, self.count):
            runs, needs = 0, set()
            for o in self.options[j]:
                if not o.run & closed and o.edge.quantity <= self.left[o.need]:
                    runs |= o.run
                    needs.add(o.need)
            by_run.append(runs)
            wants.append(needs)
        masses = self.mass[i:]
        most = _heaviest(masses, by_run)
        # A need has as many places as the smallest lots for it would fill.
        places, free = {}, 1
        for need in self.needs_later[i]:
            room, seats = self.left[need], 0
            for quantity in sorted(self.pieces[i + k] for k, needs in enumerate(wants) if need in needs):
                room -= quantity
                if room < 0:
                    break
                seats, free = seats | free, free << 1
            places[need] = seats
        return min(most, _heaviest(masses, [sum(places[n] for n in needs) for needs in wants]))

    def heaviest(self, i: int, closed: int, used: int, mass: int, cost: int) -> None:
        """First only the weight, which counts most. Leaves every branch that cannot beat the best so far."""
        self._tick()
        if mass > self.best[0]:
            filled = sum(left == 0 for left in self.left)
            slack = min(e.slack_minutes for e in self.chosen)
            self.best, self.best_edges = (mass, filled, -cost, slack), tuple(self.chosen)
        if i == self.count or mass + self.rest_mass[i] <= self.best[0]:
            return
        state = (*self._rest(i, closed, used),)
        if any(m >= mass and c <= cost for m, c in self.weighed.get(state, ())):
            return
        self.weighed.setdefault(state, []).append((mass, cost))
        if mass + self.reachable(i, closed) <= self.best[0]:
            return
        for o in self.options[i]:
            if self._open(o, closed, cost):
                self._take(o)
                self.heaviest(
                    i + 1, closed | o.closes, used | o.run, mass + self.mass[i], cost + o.edge.landed_fils
                )
                self._undo(o)
        self.heaviest(i + 1, closed, used, mass, cost)

    def finest(self, i: int, closed: int, used: int, mass: int, filled: int, cost: int, slack: int) -> None:
        """Then, among the plans with that weight: most needs filled, lowest cost, most slack, first by name."""
        self._tick()
        if i == self.count:
            score = (mass, filled, -cost, 0 if slack == NO_TRIP else slack)
            if score > self.best or (score == self.best and self._keys(self.chosen) < self._keys(self.best_edges)):
                self.best, self.best_edges = score, tuple(self.chosen)
            return
        if mass + self.rest_mass[i] < self.best[0]:
            return
        if self._seen_better(i, closed, used, mass, filled, cost, slack):
            return
        if mass + self.reachable(i, closed) < self.best[0]:
            return
        if (filled + self._could_fill(i), -cost - self._least_cost(i, closed, self.best[0] - mass)) < self.best[
            1:3
        ]:
            return
        for o in self.options[i]:
            if self._open(o, closed, cost):
                self._take(o)
                self.finest(
                    i + 1, closed | o.closes, used | o.run, mass + self.mass[i], filled + (self.left[o.need] == 0),
                    cost + o.edge.landed_fils, min(slack, o.edge.slack_minutes),
                )  # fmt: skip
                self._undo(o)
        self.finest(i + 1, closed, used, mass, filled, cost, slack)

    def _could_fill(self, i: int) -> int:
        """How many more needs could still be met to the last piece. Each of them takes a lot of its own."""
        exact = [n for n in self.needs_later[i] if self.left[n] and self.sums[i][n] >> self.left[n] & 1]
        return min(len(exact), self.count - i)

    def _least_cost(self, i: int, closed: int, missing: int) -> int:
        """At least this much more has to be paid to move the weight that is still missing."""
        lots = 0
        while missing > 0:
            missing -= self.mass[i + lots]
            lots += 1
        runs = (quote for run, quote in self.quotes if not run & closed)
        by_run = sum(quote for quote, _ in zip(runs, range(lots), strict=False))
        every_lot = self.best[0] == sum(e.mass_g for e in self.chosen) + self.rest_mass[i]
        prices = sum(self.price[i:]) if every_lot else sum(sorted(self.price[i:])[:lots])
        return max(by_run + prices, self.rest_cost[i] if every_lot else 0)

    def _tick(self) -> None:
        self.explored += 1
        if self.explored == self.max_steps or self.explored % 64 == 0 and time.perf_counter() > self.stop_at:
            raise _TimeUp

    def _open(self, o: _Option, closed: int, cost: int) -> bool:
        e = o.edge
        if o.run & closed or e.quantity > self.left[o.need] or cost + e.landed_fils > self.budget:
            return False
        return e.gate not in self.busy or self._fits(e)

    def _take(self, o: _Option) -> None:
        self.left[o.need] -= o.edge.quantity
        self.chosen.append(o.edge)

    def _undo(self, o: _Option) -> None:
        self.chosen.pop()
        self.left[o.need] += o.edge.quantity

    def _rest(self, i: int, closed: int, used: int) -> tuple:
        """What is left for the lots from i on. With a busy gate it also matters which runs are at it."""
        runs = (used, closed) if self.busy else closed & self.runs_later[i]
        return (i, runs, *(self.left[n] for n in self.needs_later[i]))

    def _fits(self, edge: Edge) -> bool:
        loading = [(e.pickup_start, e.pickup_end) for e in self.chosen if e.gate == edge.gate]
        together = [*self.windows[edge.gate], *loading, (edge.pickup_start, edge.pickup_end)]
        return peak(together) <= self.capacity[edge.gate]

    @staticmethod
    def _keys(edges: Sequence[Edge]) -> list[tuple[str, str, str]]:
        return sorted(e.key for e in edges)

    def _seen_better(self, i: int, closed: int, used: int, mass: int, filled: int, cost: int, slack: int) -> bool:
        """Was the same rest of the evening reached before, and at least as well?"""
        keys = self._keys(self.chosen)
        before = self.seen.setdefault(self._rest(i, closed, used), [])
        for b_mass, b_filled, b_cost, b_slack, b_keys in before:
            if b_mass >= mass and b_filled >= filled and b_cost <= cost and b_slack >= slack:
                same = (b_mass, b_filled, b_cost) == (mass, filled, cost)
                if not same or (len(b_keys) == len(keys) and b_keys <= keys):
                    return True
        before.append((mass, filled, cost, slack, keys))
        return False


def solve_exact(
    snapshot: Snapshot,
    edges: Sequence[Edge],
    *,
    time_limit_s: float = 2.0,
    max_steps: int | None = None,
    candidate_warning: int = 2000,
) -> PlanResult:
    started = time.perf_counter()
    # Starting from the greedy plan means a timeout can never return something worse than it.
    first = solve_greedy(snapshot, edges)
    search = _Search(snapshot, edges, started + time_limit_s, max_steps)
    search.start_from(first.edges, first.objective.demands_filled)
    status, weight_proven = OPTIMAL, False
    try:
        search.heaviest(0, 0, 0, 0, 0)
        weight_proven = True
        search.finest(0, 0, 0, 0, 0, 0, NO_TRIP)
    except _TimeUp:
        status = NOT_PROVEN
    chosen = tuple(sorted(search.best_edges, key=lambda e: e.key))
    warnings = []
    if status == NOT_PROVEN and weight_proven:
        warnings.append(
            "No plan moves more weight. Whether another one moves it for less was not checked to the end."
        )
    if len(edges) > candidate_warning:
        warnings.append(f"{len(edges)} candidate trips is above {candidate_warning}; narrow the operation")
    return PlanResult(
        solver="exact_branch_and_bound",
        status=status,
        edges=chosen,
        objective=evaluate(snapshot, chosen),
        runtime_ms=(time.perf_counter() - started) * 1000,
        explored=search.explored,
        warnings=tuple(warnings),
    )
