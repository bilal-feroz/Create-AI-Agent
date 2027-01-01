"""Lots, demands and carrier slots: created as drafts, usable only after their owner confirms."""

import hashlib
import uuid

from sqlalchemy import func, select

from app.agent.extraction.draft import Draft
from app.agent.snapshot import lot_snap, policy_snap
from app.domain.context import Ctx
from app.domain.enums import Condition, DemandState, LotState, Role, SlotState
from app.domain.errors import Conflict, Forbidden, NotFound
from app.domain.facts import DemandFacts, LotFacts, SlotFacts
from app.domain.reasons import Reason
from app.domain.transitions import move
from app.persistence.models import CarrierSlot, Demand, Gate, MaterialLot, RawSubmission, RouteAssumption, Vehicle
from app.planner.feasibility import check_lot

EDITABLE_LOT = (LotState.DRAFT, LotState.REVIEW_REQUIRED, LotState.ELIGIBLE_AVAILABLE)


def fetch(ctx: Ctx, model, entity_id: uuid.UUID, label: str):
    """Load a record of this operation. Records elsewhere look like they do not exist."""
    row = ctx.session.get(model, entity_id, populate_existing=True)
    if row is None or row.operation_id != ctx.op.id:
        raise NotFound(f"{label.upper()}_NOT_FOUND", f"No such {label}")
    return row


def owned(ctx: Ctx, row, org_field: str, label: str):
    if ctx.actor is None or getattr(row, org_field) != ctx.actor.org_id:
        raise Forbidden("NOT_YOURS", f"This {label} belongs to another organisation")
    return row


def check_version(row, expected: int | None) -> None:
    if expected is not None and row.version != expected:
        raise Conflict(
            "STALE_VERSION",
            "This changed since you opened it. Refresh and check it again.",
            current=row.version,
        )


def _next_code(ctx: Ctx, model, prefix: str) -> str:
    count = ctx.session.scalar(select(func.count()).where(model.operation_id == ctx.op.id))
    return f"{prefix}{count + 1}"


def _accepting(ctx: Ctx) -> None:
    if ctx.op.state not in ("DRAFT", "ACTIVE", "PAUSED"):
        raise Conflict("INTAKE_CLOSED", "This operation no longer accepts new records")


def _known_gate(ctx: Ctx, code: str) -> None:
    if not ctx.session.scalar(select(Gate.id).where(Gate.operation_id == ctx.op.id, Gate.code == code)):
        raise Conflict(Reason.GATE_NOT_AUTHORIZED, f"Gate {code} is not part of this operation")


def record_submission(
    ctx: Ctx, kind: str, text: str, draft: Draft, photo_sha256: str | None = None
) -> RawSubmission:
    """Keep the exact words, and what was read from them, before anyone confirms anything."""
    submission = RawSubmission(
        id=uuid.uuid4(),
        operation_id=ctx.op.id,
        actor_id=ctx.actor.user_id,
        kind=kind,
        language=draft.language,
        text=text,
        sha256=hashlib.sha256(text.encode()).hexdigest(),
        photo_sha256=photo_sha256,
        parser=draft.parser,
        parse_status=draft.status,
        fields=draft.fields,
        questions=draft.questions,
        created_at=ctx.now,
    )
    ctx.session.add(submission)
    ctx.session.flush()
    return submission


def create_lot(
    ctx: Ctx, title: str, *, code: str | None = None, submission_id=None, fixed_id: uuid.UUID | None = None
) -> MaterialLot:
    actor = ctx.require_role(Role.SUPPLIER)
    _accepting(ctx)
    lot = MaterialLot(
        id=fixed_id or uuid.uuid4(),
        operation_id=ctx.op.id,
        code=code or _next_code(ctx, MaterialLot, "L"),
        title=title,
        supplier_org_id=actor.org_id,
        created_by=actor.user_id,
        submission_id=submission_id,
        state=LotState.DRAFT,
    )
    ctx.session.add(lot)
    ctx.session.flush()
    ctx.emit("LOT_SUBMITTED", lot, f"Lot {lot.code} submitted: {title}", lot_id=lot.id)
    return lot


def create_lots_from_photo(ctx: Ctx, note: str, found: list[tuple[str, Draft]], sha256: str) -> MaterialLot:
    """One draft for each kind of item. None of them can be planned before the supplier has confirmed it."""
    actor = ctx.require_role(Role.SUPPLIER)
    lots = []
    for title, draft in found:
        saved = record_submission(ctx, "lot", note, draft, photo_sha256=sha256)
        lots.append(create_lot(ctx, title, submission_id=saved.id))
    kinds = ", ".join(f"{lot.code} {lot.title}" for lot in lots)
    ctx.as_agent().emit("PHOTO_READ", lots[0], f"Found in a photo from {actor.name}: {kinds}", reader=draft.parser)
    return lots[0]


def confirm_lot(ctx: Ctx, lot: MaterialLot, facts: LotFacts, expected_version: int | None = None) -> MaterialLot:
    """The supplier vouches for the facts. Unsafe lots are excluded, incomplete ones wait."""
    actor = ctx.require_role(Role.SUPPLIER)
    owned(ctx, lot, "supplier_org_id", "lot")
    _accepting(ctx)
    check_version(lot, expected_version)
    if lot.state not in EDITABLE_LOT:
        raise Conflict("LOT_LOCKED", f"Lot {lot.code} is {lot.state} and cannot be edited", state=lot.state)
    _known_gate(ctx, facts.gate_code)
    for name, value in facts.model_dump().items():
        setattr(lot, name, value)

    findings = check_lot(lot_snap(lot, lambda v: v, confirmed=True), policy_snap(ctx.policy))
    lot.block_reasons = [f.as_dict() for f in findings]
    codes = [f.code for f in findings]
    if not findings:
        if lot.state != LotState.ELIGIBLE_AVAILABLE:
            move(lot, LotState.ELIGIBLE_AVAILABLE)
        lot.confirmed_by, lot.confirmed_at = actor.user_id, ctx.now
        ctx.emit("LOT_CONFIRMED", lot, f"Lot {lot.code} confirmed by {actor.name}", lot_id=lot.id)
    else:
        # Missing facts can still be supplied. A banned item type or damage cannot be fixed.
        banned = (
            facts.powered
            or facts.condition == Condition.DAMAGED
            or (facts.category is not None and facts.category not in ctx.policy.allowed_categories)
        )
        target = LotState.EXCLUDED if banned else LotState.REVIEW_REQUIRED
        if lot.state != target:
            move(lot, target)
        lot.confirmed_by = lot.confirmed_at = None
        verb = "excluded" if target == LotState.EXCLUDED else "needs more facts"
        ctx.emit(
            f"LOT_{target}", lot, f"Lot {lot.code} {verb}: {findings[0].message}",
            lot_id=lot.id, reason=codes[0], findings=lot.block_reasons,
        )  # fmt: skip
    ctx.request_replan(f"Lot {lot.code} updated")
    return lot


def create_demand(
    ctx: Ctx, title: str, *, code: str | None = None, submission_id=None, fixed_id: uuid.UUID | None = None
) -> Demand:
    actor = ctx.require_role(Role.RECIPIENT)
    _accepting(ctx)
    demand = Demand(
        id=fixed_id or uuid.uuid4(),
        operation_id=ctx.op.id,
        code=code or _next_code(ctx, Demand, "N"),
        title=title,
        recipient_org_id=actor.org_id,
        created_by=actor.user_id,
        submission_id=submission_id,
        state=DemandState.DRAFT,
    )
    ctx.session.add(demand)
    ctx.session.flush()
    ctx.emit("DEMAND_SUBMITTED", demand, f"Need {demand.code} submitted: {title}")
    return demand


def confirm_demand(ctx: Ctx, demand: Demand, facts: DemandFacts, expected_version: int | None = None) -> Demand:
    actor = ctx.require_role(Role.RECIPIENT)
    owned(ctx, demand, "recipient_org_id", "need")
    _accepting(ctx)
    check_version(demand, expected_version)
    if demand.reserved_quantity or demand.fulfilled_quantity:
        raise Conflict("DEMAND_LOCKED", f"Need {demand.code} already has items reserved")
    for name, value in facts.model_dump().items():
        setattr(demand, name, value)
    demand.state = DemandState.VERIFIED_OPEN
    demand.cancel_reason = None
    demand.confirmed_by, demand.confirmed_at = actor.user_id, ctx.now
    ctx.emit("DEMAND_CONFIRMED", demand, f"Need {demand.code} confirmed by {actor.name}")
    ctx.request_replan(f"Need {demand.code} updated")
    return demand


def create_slot(
    ctx: Ctx, facts: SlotFacts, *, code: str | None = None, fixed_id: uuid.UUID | None = None
) -> CarrierSlot:
    actor = ctx.require_role(Role.CARRIER)
    _accepting(ctx)
    _known_gate(ctx, facts.gate_code)
    known = set(
        ctx.session.scalars(
            select(RouteAssumption.destination).where(
                RouteAssumption.operation_id == ctx.op.id, RouteAssumption.gate_code == facts.gate_code
            )
        )
    )
    unknown = sorted(set(facts.destinations) - known)
    if unknown:
        raise Conflict(Reason.NO_ROUTE_ASSUMPTION, f"No approved route to {', '.join(unknown)}")
    vehicle = ctx.session.scalars(
        select(Vehicle).where(Vehicle.operation_id == ctx.op.id, Vehicle.code == facts.vehicle)
    ).one_or_none()
    if vehicle is None:
        vehicle = Vehicle(id=uuid.uuid4(), operation_id=ctx.op.id, code=facts.vehicle, carrier_org_id=actor.org_id)
        ctx.session.add(vehicle)
        ctx.session.flush()
    elif vehicle.carrier_org_id != actor.org_id:
        raise Forbidden("NOT_YOURS", "This vehicle belongs to another carrier")
    slot = CarrierSlot(
        id=fixed_id or uuid.uuid4(),
        operation_id=ctx.op.id,
        code=code or _next_code(ctx, CarrierSlot, "T"),
        vehicle=vehicle,
        carrier_org_id=actor.org_id,
        created_by=actor.user_id,
        state=SlotState.DRAFT,
        **facts.model_dump(exclude={"vehicle"}),
    )
    ctx.session.add(slot)
    ctx.session.flush()
    ctx.emit("SLOT_SUBMITTED", slot, f"Slot {slot.code} added for vehicle {vehicle.code}")
    return slot


def change_slot(ctx: Ctx, slot: CarrierSlot, values: dict) -> None:
    """A late vehicle is late for every trip it could have made at that time. A price is for one trip."""
    ctx.require_role(Role.CARRIER)
    owned(ctx, slot, "carrier_org_id", "slot")
    if start := values.get("loading_start"):
        same = select(CarrierSlot).where(
            CarrierSlot.vehicle_id == slot.vehicle_id, CarrierSlot.loading_start == slot.loading_start
        )
        for other in ctx.session.scalars(same).all():
            if not other.block_start <= start < other.block_end:
                raise Conflict(Reason.SLOT_UNAVAILABLE, "That is outside the hours this vehicle is free")
            other.loading_start = start
    if "quote_fils" in values:
        slot.quote_fils = values["quote_fils"]
    ctx.emit("SLOT_CHANGED", slot, f"Slot {slot.code} changed by {ctx.actor.name}")


def confirm_slot(ctx: Ctx, slot: CarrierSlot, expected_version: int | None = None) -> CarrierSlot:
    actor = ctx.require_role(Role.CARRIER)
    owned(ctx, slot, "carrier_org_id", "slot")
    _accepting(ctx)
    check_version(slot, expected_version)
    slot.state = SlotState.CONFIRMED
    slot.confirmed_by, slot.confirmed_at = actor.user_id, ctx.now
    ctx.emit("SLOT_CONFIRMED", slot, f"Slot {slot.code} is available (not a booking)")
    ctx.request_replan(f"Slot {slot.code} updated")
    return slot
