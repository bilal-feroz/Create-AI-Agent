"""One side changes its own price, time or number. The same checks apply as in the form."""

from datetime import datetime

from pydantic import ValidationError

from app.domain import intake
from app.domain.context import Ctx
from app.domain.enums import Role, SlotState
from app.domain.errors import Conflict
from app.domain.facts import DemandFacts, LotFacts, SlotFacts
from app.persistence.models import CarrierSlot, Demand, MaterialLot
from app.planner.feasibility import aed
from app.planner.types import Edge

LABELS = {
    "ready_from": "Ready from",
    "available_until": "Collect before",
    "asking_price_fils": "Price for the lot",
    "receive_from": "Receive from",
    "receive_until": "Receive until",
    "max_landed_cost_fils": "Most you pay, with delivery",
    "loading_start": "Loading starts",
    "quote_fils": "Price for the trip",
    "quantity": "Number of items",
}
TIMES = {"ready_from", "available_until", "receive_from", "receive_until", "loading_start"}


def typed(name: str, value: object) -> object:
    return datetime.fromisoformat(value) if name in TIMES else value


def shown(ctx: Ctx, name: str, value: object) -> str:
    if value is None:
        return "not given"
    return ctx.local(value) if name in TIMES else aed(value) if name.endswith("_fils") else str(value)


def record(ctx: Ctx, name: str, before: object, after: object) -> dict:
    """What is stored and shown about one changed fact."""
    return {
        "field": name,
        "label": LABELS[name],
        "before": shown(ctx, name, before),
        "after": shown(ctx, name, after),
        "value": after.isoformat() if isinstance(after, datetime) else after,
    }


def in_words(changes: list[dict]) -> str:
    return ", ".join(f"{c['label'].lower()} {c['after']} instead of {c['before']}" for c in changes)


def trip(ctx: Ctx, edge: Edge, role: Role) -> str:
    """What a trip means for one side, without the prices of the others."""
    pickup = f"{ctx.local(edge.pickup_start)} to {ctx.local(edge.pickup_end)}"
    delivery = f"{ctx.local(edge.delivery_start)} to {ctx.local(edge.delivery_end)}"
    return {
        Role.SUPPLIER: f"pickup {pickup}, {aed(edge.lot_price_fils)} for the lot",
        Role.RECIPIENT: f"delivery {delivery}, {aed(edge.landed_fils)} in total",
        Role.CARRIER: f"load {pickup}, deliver {delivery}, {aed(edge.carrier_quote_fils)} for the trip",
    }[role]


def merged(row: MaterialLot | Demand | CarrierSlot, values: dict):
    """The facts of this record with the new values, checked like a form. ValidationError if they make no sense."""
    model = {MaterialLot: LotFacts, Demand: DemandFacts, CarrierSlot: SlotFacts}[type(row)]
    stored = {name: getattr(row, name) for name in model.model_fields}
    if model is SlotFacts:
        stored["vehicle"] = row.vehicle.code
    return model(**{**stored, **values})


def apply(ctx: Ctx, role: Role, row: MaterialLot | Demand | CarrierSlot, changes: list[dict]) -> None:
    """Store the new values as this person's own confirmed facts."""
    values = {c["field"]: typed(c["field"], c["value"]) for c in changes}
    try:
        facts = merged(row, values)
    except ValidationError as err:
        raise Conflict("CHANGE_OUTDATED", "This no longer fits. Please write it again.") from err
    if role == Role.SUPPLIER:
        intake.confirm_lot(ctx, row, facts)
    elif role == Role.RECIPIENT:
        intake.confirm_demand(ctx, row, facts)
    elif row.state == SlotState.CONFIRMED:
        intake.change_slot(ctx, row, values)
