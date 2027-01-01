"""Expand a snapshot into every candidate trip, keeping the refused ones with their reasons."""

from collections import Counter

from app.domain.reasons import Reason
from app.planner.feasibility import check_lot, check_match, check_trip
from app.planner.types import Candidate, Edge, Finding, Snapshot


def generate(snapshot: Snapshot) -> list[Candidate]:
    held = {u.lot_id for u in snapshot.locked}
    out: list[Candidate] = []
    for lot in sorted(snapshot.lots, key=lambda x: x.code):
        if lot.id in held:
            continue

        def refuse(findings, demand=None, slot=None, lot=lot):
            out.append(
                Candidate(
                    lot.id,
                    lot.code,
                    demand and demand.id,
                    demand and demand.code,
                    slot and slot.id,
                    slot and slot.code,
                    tuple(findings),
                )
            )

        blocked = check_lot(lot, snapshot.policy)
        if lot.attempts >= snapshot.policy.max_offer_attempts:
            blocked.append(
                Finding(
                    Reason.ATTEMPTS_EXHAUSTED,
                    f"Already offered {lot.attempts} times",
                    lot.attempts,
                    snapshot.policy.max_offer_attempts,
                )
            )
        if blocked:
            refuse(blocked)
            continue

        for demand in sorted(snapshot.demands, key=lambda x: x.code):
            if (lot.id, demand.id) in snapshot.blocked_pairs:
                refuse([Finding(Reason.COUNTERPARTY_CANCELLED, "This recipient already turned it down")], demand)
                continue
            mismatch = check_match(lot, demand)
            if mismatch:
                refuse(mismatch, demand)
                continue
            serving = [s for s in snapshot.slots if demand.location in s.destinations]
            if not serving:
                refuse([Finding(Reason.SLOT_UNAVAILABLE, f"No vehicle serves {demand.location}")], demand)
            for slot in sorted(serving, key=lambda x: x.code):
                findings, edge = check_trip(snapshot, lot, demand, slot)
                if edge is None:
                    refuse(findings, demand, slot)
                else:
                    out.append(Candidate(lot.id, lot.code, demand.id, demand.code, slot.id, slot.code, (), edge))
    return out


def closest(candidates: list[Candidate], lot_id: str) -> Candidate | None:
    """The trip that came nearest to working. An open need says more than one that is gone."""
    near = [
        c for c in candidates if c.lot_id == lot_id and all(f.code != Reason.TYPE_MISMATCH for f in c.findings)
    ]

    def distance(c: Candidate) -> tuple[bool, int]:
        gone = (Reason.NO_VERIFIED_DEMAND, Reason.COUNTERPARTY_CANCELLED)
        return any(f.code in gone for f in c.findings), len(c.findings)

    return min(near, key=distance, default=None)


def feasible_edges(candidates: list[Candidate]) -> list[Edge]:
    return sorted((c.edge for c in candidates if c.edge), key=lambda e: e.key)


def reject_counts(candidates: list[Candidate]) -> dict[str, int]:
    return dict(sorted(Counter(str(f.code) for c in candidates for f in c.findings).items()))
