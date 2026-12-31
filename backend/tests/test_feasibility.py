"""AT02: each rejection reason, triggered by changing one fact on a trip that is otherwise fine."""

from dataclasses import replace
from datetime import timedelta

import pytest

from app.domain.reasons import Reason
from app.fixtures.canonical import at
from app.fixtures.snapshots import canonical_snapshot
from app.planner.constraints import PlanBuilder
from app.planner.feasibility import check_lot, check_match, check_trip

SNAP = canonical_snapshot()
LOT, NEED, SLOT = SNAP.lots[0], SNAP.demands[0], SNAP.slots[0]


def codes(findings):
    return {f.code for f in findings}


def test_the_unchanged_trip_is_feasible():
    assert check_lot(LOT, SNAP.policy) == []
    assert check_match(LOT, NEED) == []
    findings, edge = check_trip(SNAP, LOT, NEED, SLOT)
    assert findings == []
    assert (edge.pickup_end, edge.delivery_end) == (at("19:20"), at("19:50"))


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"category": "STRUCTURAL_COMPONENT"}, Reason.UNSAFE_CATEGORY),
        ({"category": "POWERED_SIGN"}, Reason.UNSAFE_CATEGORY),
        ({"powered": True}, Reason.UNSAFE_CATEGORY),
        ({"nonstructural": False}, Reason.UNSAFE_CATEGORY),
        ({"nonhazardous": False}, Reason.UNSAFE_CATEGORY),
        ({"condition": "DAMAGED"}, Reason.CONDITION_MISMATCH),
        ({"dims": None}, Reason.UNCONFIRMED_FACTS),
        ({"unit_mass_g": None}, Reason.UNCONFIRMED_FACTS),
        ({"packed_volume_l": None}, Reason.UNCONFIRMED_FACTS),
        ({"confirmed": False}, Reason.UNCONFIRMED_FACTS),
        ({"release_confirmed": False}, Reason.RELEASE_MISSING),
        ({"branding": "BRANDED"}, Reason.BRAND_CONSENT_MISSING),
    ],
)
def test_lot_refusals(change, reason):
    assert reason in codes(check_lot(replace(LOT, **change), SNAP.policy))


def test_branded_lot_with_permission_is_allowed():
    assert check_lot(replace(LOT, branding="BRANDED", brand_release=True), SNAP.policy) == []


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"verified": False}, Reason.NO_VERIFIED_DEMAND),
        ({"remaining": 0}, Reason.NO_VERIFIED_DEMAND),
        ({"category": "CARPET_TILE"}, Reason.TYPE_MISMATCH),
        ({"materials": ("MDF",)}, Reason.MATERIAL_MISMATCH),
        ({"conditions": ("FAIR",)}, Reason.CONDITION_MISMATCH),
        ({"remaining": 7}, Reason.LOT_TOO_LARGE),
        ({"dims": replace(NEED.dims, width=606)}, Reason.DIMENSION_OUT_OF_TOLERANCE),
    ],
)
def test_match_refusals(change, reason):
    assert reason in codes(check_match(LOT, replace(NEED, **change)))


def test_tolerance_is_inclusive():
    assert check_match(LOT, replace(NEED, dims=replace(NEED.dims, width=605))) == []


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"confirmed": False}, Reason.SLOT_UNAVAILABLE),
        ({"block_end": at("19:45")}, Reason.SLOT_UNAVAILABLE),
        ({"gate": "G9"}, Reason.GATE_NOT_AUTHORIZED),
        ({"destinations": ("Workshop B",)}, Reason.NO_ROUTE_ASSUMPTION),
        ({"max_weight_g": 95_999}, Reason.CAPACITY_WEIGHT),
        ({"max_volume_l": 399}, Reason.CAPACITY_VOLUME),
        ({"max_length_mm": 1199}, Reason.CAPACITY_LENGTH),
        ({"quote_expires_at": SNAP.now}, Reason.QUOTE_EXPIRED),
        ({"quote_expires_at": at("18:17")}, Reason.INSUFFICIENT_DECISION_WINDOW),
        ({"loading_start": at("18:40"), "block_start": at("18:40")}, Reason.PICKUP_WINDOW),
        ({"loading_start": at("19:30")}, Reason.NO_RECEIVING_WINDOW),
        ({"loading_start": at("21:30")}, Reason.DEADLINE_BUFFER),
        ({"quote_fils": 13_001}, Reason.COST_CAP),
    ],
)
def test_trip_refusals(change, reason):
    findings, edge = check_trip(SNAP, LOT, NEED, replace(SLOT, **change))
    assert edge is None
    assert reason in codes(findings)


def test_egress_message_shows_both_times():
    findings, _ = check_trip(SNAP, LOT, NEED, replace(SLOT, loading_start=at("21:32")))
    finding = next(f for f in findings if f.code == Reason.DEADLINE_BUFFER)
    assert finding.message == "Planned egress 21:52 is after the latest 21:45"


def test_offer_expires_before_the_last_moment_to_prepare():
    late = replace(SNAP, now=at("18:46"))
    _, edge = check_trip(late, LOT, NEED, SLOT)
    assert edge.expires_at == at("18:50")
    too_late = replace(SNAP, now=at("18:48"))
    findings, edge = check_trip(too_late, LOT, NEED, SLOT)
    assert edge is None and Reason.INSUFFICIENT_DECISION_WINDOW in codes(findings)


def test_cost_over_auto_authority_is_feasible_but_needs_review():
    rich = replace(NEED, max_landed_fils=40_000)
    _, edge = check_trip(SNAP, LOT, rich, replace(SLOT, quote_fils=20_000))
    assert edge.needs_review


def test_plan_limits():
    _, a = check_trip(SNAP, LOT, NEED, SLOT)
    _, b = check_trip(SNAP, LOT, SNAP.demands[1], SNAP.slots[1])
    other = replace(b, lot_id="other", lot_code="other")
    plan = PlanBuilder(SNAP)
    assert plan.blocker(a) is None
    plan.add(a)
    assert plan.blocker(other) == Reason.VEHICLE_CONFLICT
    assert plan.blocker(replace(other, vehicle="V9")) == Reason.GATE_NOT_AUTHORIZED
    later = timedelta(minutes=30)
    apart = replace(other, vehicle="V9", pickup_start=b.pickup_start + later, pickup_end=b.pickup_end + later)
    assert plan.blocker(apart) is None
    assert plan.blocker(replace(apart, lot_price_fils=60_000)) == Reason.COST_CAP
