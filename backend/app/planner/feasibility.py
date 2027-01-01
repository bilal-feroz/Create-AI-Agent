"""Feasibility checks. Each failure returns a reason code with the measured values."""

from datetime import datetime, timedelta

from app.domain.enums import SAFE_CATEGORIES, Branding, Condition
from app.domain.reasons import Reason
from app.planner.types import DemandSnap, Edge, Finding, GateSnap, LotSnap, PolicySnap, SlotSnap, Snapshot

REQUIRED_FACTS = (
    ("category", "item type"),
    ("quantity", "quantity"),
    ("material", "material"),
    ("unit_mass_g", "unit mass"),
    ("dims", "dimensions"),
    ("packed_volume_l", "packed volume"),
    ("max_packed_length_mm", "packed length"),
    ("condition", "condition"),
    ("ready_from", "ready time"),
    ("available_until", "release end time"),
    ("price_fils", "price"),
    ("branding", "branding"),
)


def minutes(value: int) -> timedelta:
    return timedelta(minutes=value)


def clock(value: datetime) -> str:
    return value.strftime("%H:%M")


def aed(fils: int) -> str:
    """Whole dirhams without decimals, the way the pages show them."""
    return f"AED {fils / 100:.{2 if fils % 100 else 0}f}"


def check_lot(lot: LotSnap, policy: PolicySnap) -> list[Finding]:
    """Safety, ownership and completeness. Failing any of these excludes the lot entirely."""
    out: list[Finding] = []
    if lot.category is not None and (
        lot.category not in SAFE_CATEGORIES or lot.category not in policy.allowed_categories
    ):
        out.append(
            Finding(
                Reason.UNSAFE_CATEGORY,
                f"{lot.category.capitalize().replace('_', ' ')} is not on the low-risk list",
                lot.category,
            )
        )
    elif lot.powered:
        out.append(Finding(Reason.UNSAFE_CATEGORY, "Powered items are not handled"))
    if not lot.nonstructural:
        out.append(Finding(Reason.UNSAFE_CATEGORY, "The supplier has not confirmed that it carries no load"))
    if not lot.nonhazardous:
        out.append(Finding(Reason.UNSAFE_CATEGORY, "The supplier has not confirmed that it is harmless"))
    if lot.condition == Condition.DAMAGED:
        out.append(Finding(Reason.CONDITION_MISMATCH, "Damaged items are not handled", lot.condition))
    missing = [label for attr, label in REQUIRED_FACTS if getattr(lot, attr) is None]
    if missing:
        out.append(Finding(Reason.UNCONFIRMED_FACTS, f"Unknown: {', '.join(missing)}", missing))
    elif not lot.confirmed:
        out.append(Finding(Reason.UNCONFIRMED_FACTS, "The supplier has not confirmed these facts"))
    if not lot.release_confirmed:
        out.append(Finding(Reason.RELEASE_MISSING, "Ownership and release are not confirmed"))
    if lot.branding == Branding.BRANDED and not lot.brand_release:
        out.append(Finding(Reason.BRAND_CONSENT_MISSING, "Branded item without permission to pass it on"))
    return out


def check_match(lot: LotSnap, demand: DemandSnap) -> list[Finding]:
    """Does the item itself meet the recipient's requirement?"""
    if not demand.verified or demand.remaining <= 0:
        why = "They already have what they need" if demand.verified else "No longer an open, confirmed need"
        return [Finding(Reason.NO_VERIFIED_DEMAND, why, demand.remaining, 1)]
    if lot.category != demand.category:
        return [Finding(Reason.TYPE_MISMATCH, "Different item type", lot.category, demand.category)]
    out: list[Finding] = []
    if lot.material not in demand.materials:
        out.append(
            Finding(Reason.MATERIAL_MISMATCH, "Material not accepted", lot.material, list(demand.materials))
        )
    if lot.condition not in demand.conditions:
        out.append(
            Finding(Reason.CONDITION_MISMATCH, "Condition not accepted", lot.condition, list(demand.conditions))
        )
    for axis in ("length", "width", "height"):
        measured = getattr(lot.dims, axis)
        target, tol = getattr(demand.dims, axis), getattr(demand.tolerance, axis)
        if abs(measured - target) > tol:
            low, high = target - tol, target + tol
            out.append(
                Finding(
                    Reason.DIMENSION_OUT_OF_TOLERANCE,
                    f"{axis.capitalize()} {measured} mm is outside {low}-{high} mm",
                    measured,
                    [low, high],
                )
            )
    if lot.quantity > demand.remaining:
        out.append(
            Finding(
                Reason.LOT_TOO_LARGE,
                f"Lot of {lot.quantity} is more than the {demand.remaining} still needed",
                lot.quantity,
                demand.remaining,
            )
        )
    return out


def latest_egress(snapshot: Snapshot) -> datetime:
    return snapshot.deadline - minutes(snapshot.policy.clearance_buffer_minutes)


def find_gate(snapshot: Snapshot, code: str) -> GateSnap | None:
    return next((g for g in snapshot.gates if g.code == code), None)


def travel_minutes(snapshot: Snapshot, gate: str, destination: str) -> int | None:
    return next((r.minutes for r in snapshot.routes if r.gate == gate and r.destination == destination), None)


def last_call(policy: PolicySnap, lot: LotSnap, slot: SlotSnap) -> datetime:
    """After this moment nobody can answer an offer for this trip any more."""
    return min(slot.loading_start - minutes(policy.min_notice_minutes), slot.quote_expires_at, lot.available_until)


def _check_capacity(lot: LotSnap, slot: SlotSnap) -> list[Finding]:
    out = []
    for code, label, unit, measured, limit in (
        (Reason.CAPACITY_WEIGHT, "Weight", "g", lot.mass_g, slot.max_weight_g),
        (Reason.CAPACITY_VOLUME, "Packed volume", "L", lot.packed_volume_l, slot.max_volume_l),
        (Reason.CAPACITY_LENGTH, "Packed length", "mm", lot.max_packed_length_mm, slot.max_length_mm),
    ):
        if measured > limit:
            out.append(Finding(code, f"{label} {measured} {unit} is over {limit} {unit}", measured, limit))
    return out


def check_trip(
    snapshot: Snapshot, lot: LotSnap, demand: DemandSnap, slot: SlotSnap
) -> tuple[list[Finding], Edge | None]:
    """Can this vehicle slot move the lot in time, in budget and through the gate?"""
    policy, now = snapshot.policy, snapshot.now
    out: list[Finding] = []

    if not slot.confirmed:
        out.append(Finding(Reason.SLOT_UNAVAILABLE, "The carrier has not confirmed this slot"))
    gate = find_gate(snapshot, slot.gate)
    if gate is None or slot.gate != lot.gate:
        out.append(Finding(Reason.GATE_NOT_AUTHORIZED, "Gate is not authorised", slot.gate, lot.gate))
    travel = travel_minutes(snapshot, slot.gate, demand.location)
    if travel is None or demand.location not in slot.destinations:
        out.append(Finding(Reason.NO_ROUTE_ASSUMPTION, f"No approved route to {demand.location}"))
    out += _check_capacity(lot, slot)
    if slot.quote_expires_at <= now:
        out.append(
            Finding(
                Reason.QUOTE_EXPIRED,
                f"Quote expired at {clock(slot.quote_expires_at)}",
                slot.quote_expires_at,
                now,
            )
        )
    if gate is None or travel is None:
        return out, None

    start = slot.loading_start
    earliest = max(lot.ready_from, now + minutes(policy.min_notice_minutes), slot.block_start, gate.opens_at)
    if start < earliest:
        out.append(
            Finding(
                Reason.PICKUP_WINDOW,
                f"Loading at {clock(start)} is before the earliest possible {clock(earliest)}",
                start,
                earliest,
            )
        )
    pickup_end = start + minutes(slot.loading_minutes)
    cutoff = latest_egress(snapshot)
    if pickup_end > cutoff:
        out.append(
            Finding(
                Reason.DEADLINE_BUFFER,
                f"Planned egress {clock(pickup_end)} is after the latest {clock(cutoff)}",
                pickup_end,
                cutoff,
            )
        )
    latest = min(lot.available_until, gate.closes_at)
    if pickup_end > latest:
        out.append(
            Finding(
                Reason.PICKUP_WINDOW,
                f"Loading ends {clock(pickup_end)}, after the gate or release window closes {clock(latest)}",
                pickup_end,
                latest,
            )
        )

    delivery_start = pickup_end + minutes(travel)
    delivery_end = delivery_start + minutes(slot.unloading_minutes)
    if delivery_start < demand.receive_from or delivery_end > demand.receive_until:
        out.append(
            Finding(
                Reason.NO_RECEIVING_WINDOW,
                f"Delivery {clock(delivery_start)}-{clock(delivery_end)} is outside receiving "
                f"{clock(demand.receive_from)}-{clock(demand.receive_until)}",
                [delivery_start.isoformat(), delivery_end.isoformat()],
                [demand.receive_from.isoformat(), demand.receive_until.isoformat()],
            )
        )
    if delivery_end > slot.block_end:
        out.append(
            Finding(
                Reason.SLOT_UNAVAILABLE,
                f"Delivery ends {clock(delivery_end)}, after the vehicle is due back {clock(slot.block_end)}",
                delivery_end,
                slot.block_end,
            )
        )

    expires_at = min(now + minutes(policy.offer_ttl_minutes), last_call(policy, lot, slot))
    if expires_at - now < minutes(policy.min_decision_minutes):
        out.append(
            Finding(
                Reason.INSUFFICIENT_DECISION_WINDOW,
                f"Partners would have less than {policy.min_decision_minutes} minutes to answer",
                expires_at,
                now + minutes(policy.min_decision_minutes),
            )
        )

    landed = lot.price_fils + slot.quote_fils
    limit = min(demand.max_landed_fils, policy.transaction_cap_fils)
    if landed > limit:
        out.append(Finding(Reason.COST_CAP, f"Landed cost {aed(landed)} is over {aed(limit)}", landed, limit))
    if out:
        return out, None

    return [], Edge(
        lot_id=lot.id,
        lot_code=lot.code,
        demand_id=demand.id,
        demand_code=demand.code,
        slot_id=slot.id,
        slot_code=slot.code,
        vehicle=slot.vehicle,
        block_start=slot.block_start,
        block_end=slot.block_end,
        gate=slot.gate,
        quantity=lot.quantity,
        mass_g=lot.mass_g,
        pickup_start=start,
        pickup_end=pickup_end,
        delivery_start=delivery_start,
        delivery_end=delivery_end,
        expires_at=expires_at,
        lot_price_fils=lot.price_fils,
        carrier_quote_fils=slot.quote_fils,
        slack_minutes=int((cutoff - pickup_end).total_seconds() // 60),
        needs_review=landed > policy.auto_authority_fils,
    )
