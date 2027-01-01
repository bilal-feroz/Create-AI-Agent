"""Planner snapshots built straight from fixtures, for tests and the benchmark."""

import random
from dataclasses import replace
from datetime import datetime, timedelta
from types import ModuleType

from app.domain.facts import LotFacts
from app.fixtures import canonical as fx
from app.planner.types import (
    DemandSnap,
    Dims,
    GateSnap,
    LotSnap,
    PolicySnap,
    RouteSnap,
    SlotSnap,
    Snapshot,
)


def _policy(data: ModuleType = fx, **changes) -> PolicySnap:
    values = {k: v for k, v in data.POLICY.items() if k != "cancellation_fee_fils"}
    values["allowed_categories"] = tuple(values["allowed_categories"])
    return PolicySnap(version=1, **{**values, **changes})


def lot_snap(row: dict) -> LotSnap:
    facts = LotFacts(**{k: v for k, v in row.items() if k in LotFacts.model_fields})
    return LotSnap(
        id=f"lot-{row['code']}",
        code=row["code"],
        supplier_org_id=row["owner"],
        category=facts.category,
        material=facts.material,
        quantity=facts.quantity,
        unit_mass_g=facts.unit_mass_g,
        dims=Dims(*row["dims"]) if row["dims"] else None,
        packed_volume_l=facts.packed_volume_l,
        max_packed_length_mm=facts.max_packed_length_mm,
        condition=facts.condition,
        gate=facts.gate_code,
        ready_from=facts.ready_from,
        available_until=facts.available_until,
        price_fils=facts.asking_price_fils,
        release_confirmed=facts.release_confirmed,
        nonstructural=facts.nonstructural_attested,
        nonhazardous=facts.nonhazardous_attested,
        powered=facts.powered,
        branding=facts.branding,
        brand_release=facts.brand_release_confirmed,
        confirmed=facts.release_confirmed,
    )


def demand_snap(row: dict) -> DemandSnap:
    return DemandSnap(
        id=f"demand-{row['code']}",
        code=row["code"],
        recipient_org_id=row["owner"],
        category=row["category"],
        materials=tuple(row["materials"]),
        requested=row["quantity"],
        remaining=row["quantity"],
        dims=Dims(*row["dims"]),
        tolerance=Dims(*row["tolerance"]),
        conditions=("GOOD",),
        location=row["location"],
        receive_from=row["receive_from"],
        receive_until=row["receive_until"],
        max_landed_fils=row["max_landed_cost_fils"],
        handling_confirmed=True,
        verified=True,
    )


def slot_snap(row: dict) -> SlotSnap:
    return SlotSnap(
        id=f"slot-{row['code']}",
        code=row["code"],
        carrier_org_id="carrier",
        vehicle=row["vehicle"],
        block_start=row["block_start"],
        block_end=row["block_end"],
        gate=row["gate_code"],
        destinations=tuple(row["destinations"]),
        loading_start=row["loading_start"],
        loading_minutes=row["loading_minutes"],
        unloading_minutes=row["unloading_minutes"],
        max_weight_g=row["max_weight_g"],
        max_volume_l=row["max_volume_l"],
        max_length_mm=row["max_length_mm"],
        quote_fils=row["quote_fils"],
        quote_expires_at=row["quote_expires_at"],
        confirmed=True,
    )


def venue_snapshot(data: ModuleType, now: datetime | None = None) -> Snapshot:
    """A venue at the moment its agent starts."""
    return Snapshot(
        operation_id=data.__name__.rsplit(".", 1)[-1],
        version=1,
        now=now or data.START,
        deadline=data.DEADLINE,
        policy=_policy(data),
        gates=tuple(GateSnap(g["code"], g["opens_at"], g["closes_at"], g["capacity"]) for g in data.GATES),
        routes=tuple(RouteSnap(r["gate_code"], r["destination"], r["travel_minutes"]) for r in data.ROUTES),
        lots=tuple(lot_snap(row) for row in data.LOTS),
        demands=tuple(demand_snap(row) for row in data.DEMANDS),
        slots=tuple(slot_snap(row) for row in data.SLOTS),
    )


def canonical_snapshot(now: datetime = fx.START) -> Snapshot:
    return venue_snapshot(fx, now)


def _simple_lot(code: str, mass_kg: int, price_aed: int) -> LotSnap:
    base = lot_snap(fx.LOTS[0])
    return replace(
        base, id=f"lot-{code}", code=code, quantity=1, unit_mass_g=mass_kg * 1000, price_fils=price_aed * 100
    )


def _simple_demand(code: str, location: str, height: int = 18) -> DemandSnap:
    base = demand_snap(fx.DEMANDS[0])
    return replace(
        base,
        id=f"demand-{code}",
        code=code,
        requested=1,
        remaining=1,
        dims=replace(base.dims, height=height),
        tolerance=Dims(0, 0, 0),
        location=location,
        receive_from=fx.at("19:00"),
        receive_until=fx.at("21:30"),
        max_landed_fils=60_000,
    )


def contention_snapshot() -> Snapshot:
    """Two lots compete for vehicle X. Built to stress lookahead, not to look typical."""
    base = canonical_snapshot()
    small, large = _simple_lot("L01", 20, 20), _simple_lot("L02", 80, 70)
    large = replace(large, dims=replace(large.dims, height=36))
    x = replace(
        base.slots[0],
        id="slot-X",
        code="X",
        vehicle="X",
        destinations=("Small site", "Large site"),
        max_weight_g=100_000,
        quote_fils=3_000,
    )
    # Landed: small on X AED 50, small on Y AED 60, large on X AED 100. Large is too heavy for Y.
    y = replace(x, id="slot-Y", code="Y", vehicle="Y", max_weight_g=30_000, quote_fils=4_000)
    return replace(
        base,
        operation_id="contention",
        policy=_policy(operation_budget_fils=20_000),
        gates=(replace(base.gates[0], capacity=2),),
        routes=(RouteSnap("G1", "Small site", 20), RouteSnap("G1", "Large site", 20)),
        lots=(small, large),
        demands=(_simple_demand("D01", "Small site"), _simple_demand("D02", "Large site", height=36)),
        slots=(x, y),
    )


def random_snapshot(seed: int) -> Snapshot:
    """A small repeatable instance: up to 5 lots, 4 needs and 4 vehicles."""
    rng = random.Random(seed)
    base = canonical_snapshot()
    sites = [f"Site {i}" for i in range(rng.randint(2, 4))]
    lots = tuple(
        replace(
            _simple_lot(f"L{i:02}", rng.randint(5, 120), rng.randint(10, 90)),
            quantity=rng.randint(1, 4),
            packed_volume_l=rng.randint(50, 900),
        )
        for i in range(rng.randint(2, 5))
    )
    demands = []
    for i, site in enumerate(sites):
        need = rng.randint(1, 6)
        demands.append(
            replace(
                _simple_demand(f"D{i:02}", site),
                requested=need,
                remaining=need,
                max_landed_fils=rng.randint(80, 260) * 100,
            )
        )
    slots = []
    for i in range(rng.randint(2, 4)):
        loading = fx.at("19:00") + timedelta(minutes=10 * rng.randint(0, 6))
        slots.append(
            replace(
                base.slots[0],
                id=f"slot-{i}",
                code=f"S{i:02}",
                vehicle=f"V{rng.randint(0, 2)}",
                block_start=loading,
                block_end=loading + timedelta(minutes=75),
                destinations=tuple(sorted(rng.sample(sites, rng.randint(1, len(sites))))),
                loading_start=loading,
                max_weight_g=rng.choice([60, 150, 300, 500]) * 1000,
                quote_fils=rng.randint(30, 150) * 100,
                quote_expires_at=loading,
            )
        )
    return replace(
        base,
        operation_id=f"random-{seed}",
        policy=_policy(operation_budget_fils=rng.randint(200, 800) * 100),
        gates=(replace(base.gates[0], capacity=rng.randint(1, 2)),),
        routes=tuple(RouteSnap("G1", s, rng.randint(10, 35)) for s in sites),
        lots=lots,
        demands=tuple(demands),
        slots=tuple(slots),
    )


# Weight of one piece in kg, and how many pieces a lot of it has.
_GOODS = {"Panels": (18, 12, (4, 10)), "Counters": (30, 25, (1, 4)), "Screens": (40, 9, (3, 8))}


def full_hall(seed: int, lots: int = 10, buyers: int = 12, vans: int = 5) -> Snapshot:
    """A made-up busy evening: three kinds of material, more buyers than lots, and vans with several runs."""
    rng = random.Random(seed)
    base = canonical_snapshot()
    sites = [f"Site {i}" for i in range(8)]
    kinds = list(_GOODS)

    def one_lot(i: int) -> LotSnap:
        height, kg, pieces = _GOODS[kinds[i % 3]]
        lot = _simple_lot(f"L{i:02}", kg, rng.randint(10, 90))
        return replace(
            lot, dims=replace(lot.dims, height=height), quantity=rng.randint(*pieces),
            packed_volume_l=rng.randint(100, 700), available_until=fx.at("21:45"),
        )  # fmt: skip

    def one_buyer(i: int) -> DemandSnap:
        height, _, (_, most) = _GOODS[kinds[i % 3]]
        opens = fx.at("19:00") + timedelta(minutes=15 * rng.randint(0, 4))
        need = rng.randint(most // 2, most + 2)
        return replace(
            _simple_demand(f"D{i:02}", rng.choice(sites), height),
            requested=need, remaining=need, max_landed_fils=rng.randint(140, 320) * 100,
            receive_from=opens, receive_until=opens + timedelta(minutes=rng.choice([90, 120, 150])),
        )  # fmt: skip

    def one_run(van: int, run: int) -> SlotSnap:
        loading = fx.at("18:50") + timedelta(minutes=60 * run + 5 * rng.randint(0, 5))
        return replace(
            base.slots[0], id=f"slot-{van}-{run}", code=f"V{van}-{run}", vehicle=f"V{van}",
            block_start=loading, block_end=loading + timedelta(minutes=60), loading_start=loading,
            loading_minutes=10, unloading_minutes=10, destinations=tuple(sorted(rng.sample(sites, 4))),
            max_weight_g=rng.choice([100, 200, 400]) * 1000, max_volume_l=800,
            quote_fils=rng.randint(50, 130) * 100, quote_expires_at=loading,
        )  # fmt: skip

    return replace(
        base,
        operation_id=f"full-hall-{seed}",
        policy=_policy(operation_budget_fils=300_000),
        gates=(replace(base.gates[0], capacity=3),),
        routes=tuple(RouteSnap("G1", s, rng.randint(10, 30)) for s in sites),
        lots=tuple(one_lot(i) for i in range(lots)),
        demands=tuple(one_buyer(i) for i in range(buyers)),
        slots=tuple(one_run(v, r) for v in range(vans) for r in range(3)),
    )
