"""How plans are ranked: mass, then needs filled, then cost, then slack, then stable ids."""

from collections.abc import Sequence

from app.planner.types import Edge, Objective, Snapshot


def evaluate(snapshot: Snapshot, edges: Sequence[Edge]) -> Objective:
    placed: dict[str, int] = {}
    for edge in edges:
        placed[edge.demand_id] = placed.get(edge.demand_id, 0) + edge.quantity
    return Objective(
        mass_g=sum(e.mass_g for e in edges),
        demands_filled=sum(1 for d in snapshot.demands if placed.get(d.id) and placed[d.id] == d.remaining),
        cost_fils=sum(e.landed_fils for e in edges),
        min_slack_minutes=min((e.slack_minutes for e in edges), default=None),
    )


def better(a: Objective, a_edges: Sequence[Edge], b: Objective, b_edges: Sequence[Edge]) -> bool:
    """True if plan a beats plan b. Ties fall through to sorted ids, so results are repeatable."""

    def rank(o: Objective):
        return (o.mass_g, o.demands_filled, -o.cost_fils, o.min_slack_minutes or 0)

    if rank(a) != rank(b):
        return rank(a) > rank(b)
    return sorted(e.key for e in a_edges) < sorted(e.key for e in b_edges)
