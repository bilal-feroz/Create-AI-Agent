"""Planner snapshots built straight from fixtures, for tests and the benchmark."""

import random
from dataclasses import replace
from datetime import datetime, timedelta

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


def _policy(**changes) -> PolicySnap:
    values = {k: v for k, v in fx.POLICY.items() if k != "cancellation_fee_fils"}
    values["allowed_categories"] = tuple(values["allowed_categories"])
    return PolicySnap(version=1, **{**values, **changes})


def lot_snap(row: dict) -> LotSnap:
    return LotSnap(
        id=f"lot-{row['code']}",
        code=row["code"],
        supplier_org_id=row["owner"],
        category=row["category"],
        material=row["material"],
        quantity=row["quantity"],
        unit_mass_g=row["unit_mass_g"],
        dims=Dims(*row["dims"]) if row["dims"] else None,
        packed_volume_l=row["packed_volume_l"],
        max_packed_length_mm=row["max_packed_length_mm"],
        condition=row["condition"],
        gate=row["gate_code"],
        ready_from=row["ready_from"],
        available_until=row["available_until"],
        price_fils=row["asking_price_fils"],
        release_confirmed=row["release_confirmed"],
        nonstructural=row["nonstructural_attested"],
        nonhazardous=row["nonhazardous_attested"],
        powered=row["powered"],
        branding=row["branding"],
        brand_release=row["brand_release_confirmed"],
        confirmed=row["release_confirmed"],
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


def canonical_snapshot(now: datetime = fx.START) -> Snapshot:
    return Snapshot(
        operation_id="canonical",
        version=1,
        now=now,
        deadline=fx.DEADLINE,
        policy=_policy(),
        gates=tuple(GateSnap(g["code"], g["opens_at"], g["closes_at"], g["capacity"]) for g in fx.GATES),
        routes=tuple(RouteSnap(r["gate_code"], r["destination"], r["travel_minutes"]) for r in fx.ROUTES),
        lots=tuple(lot_snap(row) for row in fx.LOTS),
        demands=tuple(demand_snap(row) for row in fx.DEMANDS),
        slots=tuple(slot_snap(row) for row in fx.SLOTS),
    )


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
    small, large = _simple_lot("L01", 20, 20), _simple_lot("L02", 80, 60)
    large = replace(large, dims=replace(large.dims, height=36))
    x = replace(
        base.slots[0],
        id="slot-X",
        code="X",
        vehicle="X",
        destinations=("Small site", "Large site"),
        max_weight_g=100_000,
        quote_fils=0,
    )
    y = replace(x, id="slot-Y", code="Y", vehicle="Y", max_weight_g=30_000)
    # Small->X AED 50, small->Y AED 60, large->X AED 100.
    x, y = replace(x, quote_fils=3_000), replace(y, quote_fils=4_000)
    large = replace(large, price_fils=7_000)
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
