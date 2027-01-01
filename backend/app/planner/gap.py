"""When nothing fits, look for the one small change by one person that would make a trip work.

Only prices and times, and only by a little. Size, material, safety and ownership are never up for discussion.
"""

from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from app.domain.enums import Role
from app.domain.reasons import Reason
from app.planner.candidates import feasible_edges, generate
from app.planner.feasibility import last_call, minutes
from app.planner.solver import solve_exact
from app.planner.types import Candidate, DemandSnap, Edge, LotSnap, PlanResult, SlotSnap, Snapshot

# The most the agent may ask for: a tenth of that person's own price, or half an hour.
MAX_PERCENT = 10
MAX_MINUTES = 30
# Shorter than this is no fair time to think about it.
MIN_ANSWER_MINUTES = 5
TRIES = 6
# Whom to ask first when the same gap can be closed by several people. A budget is asked about last.
TURN = (Role.SUPPLIER, Role.CARRIER, Role.RECIPIENT)
# What the database calls a fact, and what the planner calls it.
NAMES = {"asking_price_fils": "price_fils", "max_landed_cost_fils": "max_landed_fils"}

Already = Collection[tuple[str, str, str]]


@dataclass(frozen=True, slots=True)
class Gap:
    """If this person changed this one fact, this trip would work."""

    role: Role
    org_id: str
    lot_id: str
    demand_id: str
    slot_id: str
    field: str
    value: int | datetime
    # How much is asked for, as a share of the most that may be asked for.
    size: float
    # What is in the way now.
    obstacle: str
    edge: Edge | None = None
    answer_by: datetime | None = None

    @property
    def key(self) -> tuple[str, str, str]:
        return self.lot_id, self.org_id, self.field


def _options(s: Snapshot, c: Candidate) -> Iterator[Gap]:
    """Everyone who could make this one trip work by changing one fact a little."""
    if c.slot_id is None or len(c.findings) != 1:
        return
    lot = next(x for x in s.lots if x.id == c.lot_id)
    demand = next(x for x in s.demands if x.id == c.demand_id)
    slot = next(x for x in s.slots if x.id == c.slot_id)
    finding = c.findings[0]
    # Part of this need is already promised to someone, so its facts are fixed.
    free = demand.remaining == demand.requested

    def gap(role: Role, org_id: str, name: str, value: int | datetime, size: float) -> Gap:
        return Gap(role, org_id, lot.id, demand.id, slot.id, name, value, size, finding.message)

    if finding.code == Reason.COST_CAP:
        # Whole dirhams, because nobody haggles over fils.
        over = -(-(finding.measured - finding.limit) // 100) * 100
        prices = [
            (Role.SUPPLIER, lot.supplier_org_id, "asking_price_fils", lot.price_fils, -over),
            (Role.CARRIER, slot.carrier_org_id, "quote_fils", slot.quote_fils, -over),
        ]
        if free and finding.measured <= s.policy.transaction_cap_fils:
            prices.append(
                (Role.RECIPIENT, demand.recipient_org_id, "max_landed_cost_fils", demand.max_landed_fils, over)
            )
        for role, org_id, name, now, change in prices:
            if over * 100 <= now * MAX_PERCENT:
                yield gap(role, org_id, name, now + change, over * 100 / (finding.limit * MAX_PERCENT))
        return

    def late(a: datetime, b: datetime) -> float:
        return (a - b) / timedelta(minutes=MAX_MINUTES)

    if finding.code == Reason.NO_RECEIVING_WINDOW and free:
        start, end = map(datetime.fromisoformat, finding.measured)
        early, over = late(demand.receive_from, start), late(end, demand.receive_until)
        if 0 < early <= 1 and over <= 0:
            yield gap(Role.RECIPIENT, demand.recipient_org_id, "receive_from", start, early)
        elif 0 < over <= 1 and early <= 0:
            yield gap(Role.RECIPIENT, demand.recipient_org_id, "receive_until", end, over)
    elif finding.code == Reason.PICKUP_WINDOW:
        if finding.limit == lot.ready_from and 0 < (early := late(lot.ready_from, finding.measured)) <= 1:
            yield gap(Role.SUPPLIER, lot.supplier_org_id, "ready_from", finding.measured, early)
        elif finding.limit == lot.available_until and 0 < (over := late(finding.measured, finding.limit)) <= 1:
            yield gap(Role.SUPPLIER, lot.supplier_org_id, "available_until", finding.measured, over)


def agreed(s: Snapshot, gap: Gap) -> Snapshot:
    """The same evening if that person said yes."""
    new = {NAMES.get(gap.field, gap.field): gap.value}

    def change(rows: Sequence[LotSnap | DemandSnap | SlotSnap], id_: str) -> tuple:
        return tuple(replace(x, **new) if x.id == id_ else x for x in rows)

    if gap.role == Role.SUPPLIER:
        return replace(s, lots=change(s.lots, gap.lot_id))
    if gap.role == Role.RECIPIENT:
        return replace(s, demands=change(s.demands, gap.demand_id))
    return replace(s, slots=change(s.slots, gap.slot_id))


def smallest(
    s: Snapshot,
    candidates: Sequence[Candidate],
    plan: PlanResult,
    lot_id: str,
    *,
    already: Already = (),
    waiting: Already = (),
) -> tuple[Gap, Snapshot, PlanResult] | None:
    """The least anyone could be asked for, so that this lot leaves and no other lot has to stay for it.

    Nobody is asked the same thing twice. A question that is still waiting for its answer comes first.
    """
    found = [g for c in candidates if c.lot_id == lot_id for g in _options(s, c) if g.key not in already]
    found.sort(key=lambda g: (g.key not in waiting, g.size, TURN.index(g.role), g.demand_id, g.slot_id))
    for gap in found[:TRIES]:
        then = agreed(s, gap)
        better = solve_exact(then, feasible_edges(generate(then)), time_limit_s=0.2)
        edge = next((e for e in better.edges if e.lot_id == lot_id), None)
        if edge is None or better.objective.mass_g <= plan.objective.mass_g:
            continue
        lot = next(x for x in then.lots if x.id == lot_id)
        slot = next(x for x in then.slots if x.id == edge.slot_id)
        # Afterwards everyone still has to answer the offer itself.
        latest = last_call(s.policy, lot, slot) - minutes(s.policy.min_decision_minutes)
        answer_by = min(s.now + minutes(s.policy.offer_ttl_minutes), latest)
        if answer_by >= s.now + minutes(MIN_ANSWER_MINUTES):
            return replace(gap, edge=edge, answer_by=answer_by), then, better
    return None


def find(
    s: Snapshot,
    candidates: Sequence[Candidate],
    plan: PlanResult,
    *,
    already: Already = (),
    waiting: Already = (),
    leave: Collection[str] = (),
) -> dict[str, Gap]:
    """One question for every lot that has nowhere to go. Each counts on a yes to the ones before it."""
    gone = {e.lot_id for e in plan.edges} | {u.lot_id for u in s.locked} | set(leave)
    out: dict[str, Gap] = {}
    for lot in s.lots:
        if lot.id in gone:
            continue
        if result := smallest(s, candidates, plan, lot.id, already=already, waiting=waiting):
            out[lot.id], s, plan = result
            candidates = generate(s)
    return out
