"""What someone wrote becomes a suggestion. Only they can confirm it, and only then anything changes.

Every sentence here is put together from stored records. The model never writes to anyone.
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

from pydantic import ValidationError
from sqlalchemy import select

from app.agent.extraction.draft import Day
from app.agent.replies import CHANGEABLE, Intent, Situation, Topic, Understanding
from app.agent.whatif import Outlook, try_out
from app.domain import cases, intake, messages, offers
from app.domain.context import Ctx
from app.domain.enums import (
    CaseType,
    Decision,
    OfferState,
    ProposalKind,
    ProposalState,
    Role,
    SlotState,
)
from app.domain.errors import Conflict, NotFound
from app.domain.facts import DemandFacts, LotFacts, SlotFacts
from app.domain.reasons import Reason
from app.persistence.models import CarrierSlot, Demand, MaterialLot, Message, Offer, Proposal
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
MONEY = {
    Role.SUPPLIER: "You get {lot_price} for the whole lot.",
    Role.RECIPIENT: "The total is {landed}: {lot_price} for the items and {quote} for transport.",
    Role.CARRIER: "You get {quote} for the trip.",
}
ANSWERS = {
    Topic.PICKUP_TIME: "Pickup is planned from {pickup} at gate {gate}.",
    Topic.DELIVERY_TIME: "Delivery is planned from {delivery} at {destination}.",
    Topic.PLACE: "The items go from gate {gate} to {destination}.",
    Topic.ITEMS: "It is {quantity} × {item}, {mass} kg together.",
    Topic.VEHICLE: "Vehicle {vehicle} brings the items.",
    Topic.ANSWER_DEADLINE: "Answers are due by {expires}.",
}
# What stands in the way, without the numbers of the other side.
OBSTACLES = {
    Reason.COST_CAP: "the total would be more than the buyer or the event can pay",
    Reason.NO_RECEIVING_WINDOW: "it would arrive outside the hours when someone can receive it",
    Reason.PICKUP_WINDOW: "the vehicle would load before the items are ready or after they must be gone",
    Reason.DEADLINE_BUFFER: "loading would end too close to the clearance time",
    Reason.SLOT_UNAVAILABLE: "the vehicle would be back too late",
    Reason.INSUFFICIENT_DECISION_WINDOW: "there is too little time left for everyone to answer",
    Reason.QUOTE_EXPIRED: "the price of the vehicle is no longer valid",
    Reason.LOT_TOO_LARGE: "there are more items than the buyer needs",
    Reason.GATE_NOT_AUTHORIZED: "another vehicle is loading at the gate then",
    Reason.VEHICLE_CONFLICT: "the vehicle is busy with another trip then",
}
UNCHANGED = "Nothing has changed yet."


@dataclass(frozen=True)
class Response:
    text: str
    # What the coordinator reads in the history.
    note: str
    kind: ProposalKind | None = None
    changes: list[dict] = field(default_factory=list)
    works: bool | None = None


def _row(ctx: Ctx, offer: Offer, role: Role) -> MaterialLot | Demand | CarrierSlot:
    lot, demand, slot, _ = offers.parts(ctx, offer)
    return {Role.SUPPLIER: lot, Role.RECIPIENT: demand, Role.CARRIER: slot}[role]


def _terms(ctx: Ctx, offer: Offer, role: Role) -> dict[Topic, str]:
    """The offer as this side may see it."""
    values = {**messages.facts(ctx, offer), "vehicle": offer.terms["vehicle"]}
    return {topic: text.format(**values) for topic, text in {**ANSWERS, Topic.COST: MONEY[role]}.items()}


def _standing(ctx: Ctx, offer: Offer, role: Role) -> str:
    if offer.state == OfferState.COMMITTED:
        return f"{offer.code} is booked."
    if offer.state not in offers.OPEN:
        return f"{offer.code} is closed."
    if role in offers.acceptances(ctx, offer):
        return f"You accepted {offer.code}. It is waiting for the others."
    return f"{offer.code} is waiting for your answer until {ctx.local(offer.expires_at)}."


def situation(ctx: Ctx, offer: Offer) -> Situation | None:
    """Everything the reader of a reply needs, and nothing about the other parties."""
    role = ctx.actor.role
    if role not in CHANGEABLE or offers.party_orgs(ctx, offer)[role] != ctx.actor.org_id:
        return None
    tz = ZoneInfo(ctx.op.timezone)
    row = _row(ctx, offer, role)

    def local(value):
        return value.astimezone(tz) if isinstance(value, datetime) else value

    return Situation(
        role=role,
        day=Day(ctx.op.starts_at.astimezone(tz).date(), ctx.op.timezone),
        now=local(ctx.now),
        deadline=local(ctx.op.clearance_deadline),
        offer={**_terms(ctx, offer, role), "state": _standing(ctx, offer, role)},
        current={name: local(getattr(row, name)) for name in CHANGEABLE[role]},
    )


def respond(ctx: Ctx, offer: Offer | None, read: Understanding) -> Response:
    role = ctx.actor.role
    at = situation(ctx, offer) if offer else None
    if at is None:
        return Response(f"Thanks. The coordinator can see your message. {UNCHANGED}", "sent a message")
    if read.intent == Intent.QUESTION:
        return _answer(ctx, offer, role, read.topic)
    if not offers.can_undo(ctx, offer):
        return _too_late(ctx, offer, read.intent)

    answered = role in offers.acceptances(ctx, offer)
    waiting = offer.state == OfferState.PENDING_ACCEPTANCES and not answered and ctx.now < offer.expires_at
    standing = _standing(ctx, offer, role)
    terms = " ".join(_terms(ctx, offer, role)[t] for t in _SHOWN[role])
    if read.intent == Intent.ACCEPT:
        if not waiting:
            return Response(f"{standing} You do not have to do anything now.", "agrees")
        text = f"It sounds like you accept {offer.code}. {terms} Confirm, and your answer counts. {UNCHANGED}"
        return Response(text, "seems to accept it", ProposalKind.ACCEPT)
    if read.intent == Intent.DECLINE and waiting:
        text = f"It sounds like you do not want {offer.code}. Confirm, and the agent looks for someone else."
        return Response(f"{text} {UNCHANGED}", "seems to refuse it", ProposalKind.DECLINE)
    if read.intent in (Intent.CANCEL, Intent.DECLINE):
        text = f"It sounds like you want to cancel {offer.code}. Confirm, and the agent looks for a replacement."
        return Response(f"{text} {UNCHANGED}", "may want to cancel it", ProposalKind.CANCEL)
    if read.intent == Intent.CHANGE:
        return _change(ctx, offer, at, read)
    if read.intent == Intent.NOTED:
        return Response(f"Thanks. {standing}", "sent thanks or a short note")
    text = f"I could not tell what you want to do. {UNCHANGED} Write it in other words, or use the buttons."
    return Response(text, "wrote something unclear")


# The facts that decide whether someone wants the offer.
_SHOWN = {
    Role.SUPPLIER: (Topic.PICKUP_TIME, Topic.COST),
    Role.RECIPIENT: (Topic.DELIVERY_TIME, Topic.COST),
    Role.CARRIER: (Topic.PICKUP_TIME, Topic.DELIVERY_TIME, Topic.COST),
}


def _answer(ctx: Ctx, offer: Offer, role: Role, topic: Topic) -> Response:
    standing = _standing(ctx, offer, role)
    if topic == Topic.OTHER:
        text = "I can only answer about the times, places, items and costs of this offer. The coordinator can see"
        return Response(f"{text} your question. {standing}", "asked something the agent cannot answer")
    return Response(f"{_terms(ctx, offer, role)[topic]} {standing}", f"asked about the {topic.replace('_', ' ')}")


def _too_late(ctx: Ctx, offer: Offer, intent: Intent) -> Response:
    if offer.state != OfferState.COMMITTED:
        text = f"{offer.code} is closed, so there is nothing to change. Newer offers are on this page."
        return Response(text, "wrote about a closed offer")
    text = "The items are already being handed over, so the agent cannot change this any more."
    if intent in (Intent.CANCEL, Intent.CHANGE, Intent.DECLINE):
        cases.open_case(
            ctx, CaseType.MESSAGE_NEEDS_ACTION, offer, lot_id=offer.lot_id, role=Role.COORDINATOR,
            summary=f"{ctx.actor.name} wants to change {offer.code} after the handover started",
            suggestion="Read the message and call them",
        )  # fmt: skip
        text += " The coordinator has been told."
    return Response(text, "wrote during the handover")


def _typed(name: str, value: object) -> object:
    return datetime.fromisoformat(value) if name in _TIMES else value


_TIMES = {"ready_from", "available_until", "receive_from", "receive_until", "loading_start"}


def _shown(ctx: Ctx, name: str, value: object) -> str:
    if value is None:
        return "not given"
    return ctx.local(value) if name in _TIMES else aed(value) if name.endswith("_fils") else str(value)


def _with(row, values: dict):
    """The facts of this record with the new values, checked like a form. ValidationError if they make no sense."""
    model = {MaterialLot: LotFacts, Demand: DemandFacts, CarrierSlot: SlotFacts}[type(row)]
    stored = {name: getattr(row, name) for name in model.model_fields}
    if model is SlotFacts:
        stored["vehicle"] = row.vehicle.code
    return model(**{**stored, **values})


def _change(ctx: Ctx, offer: Offer, at: Situation, read: Understanding) -> Response:
    values = {name: _typed(name, r.value) for name, r in read.changes.items()}
    values = {name: value for name, value in values.items() if value != at.current[name]}
    if not values:
        text = f"I understood that something has to be different, but not what. {UNCHANGED}"
        return Response(f"{text} Which time, price or number do you need?", "asks for a change, but not which")
    changes = [
        {
            "field": name,
            "label": LABELS[name],
            "before": _shown(ctx, name, at.current[name]),
            "after": _shown(ctx, name, value),
            "value": value.isoformat() if isinstance(value, datetime) else value,
        }
        for name, value in values.items()
    ]
    what = ", ".join(f"{c['label'].lower()} {c['after']} instead of {c['before']}" for c in changes)
    understood = f"I understood: {what}."
    row = _row(ctx, offer, at.role)
    try:
        _with(row, values)
    except ValidationError:
        fix, others = "Please check them.", [n for n in CHANGEABLE[at.role][:2] if n not in values]
        if at.role == Role.CARRIER:
            fix = f"The vehicle is free from {ctx.local(row.block_start)} to {ctx.local(row.block_end)}."
        elif len(others) == 1:
            other = others[0]
            fix = f"{LABELS[other]} is still {_shown(ctx, other, at.current[other])}. What should that be instead?"
        text = f"{understood} That does not fit with the other times or numbers I have. {fix} {UNCHANGED}"
        return Response(text, f"asks for {what}. The agent asked back, because that alone does not add up")
    if at.role == Role.RECIPIENT and (row.reserved_quantity > offer.quantity or row.fulfilled_quantity):
        text = f"{understood} Part of this need is already booked or delivered, so the agent cannot change it."
        return Response(f"{text} The coordinator can see your message.", "asks for a change to a split need")

    outlook = try_out(ctx.session, ctx.op, ctx.policy, ctx.now, offer, at.role, values)
    if outlook.fits_now:
        terms = " ".join(_terms(ctx, offer, at.role)[t] for t in _SHOWN[at.role])
        text = f"{understood} {offer.code} already fits that. {terms} {_standing(ctx, offer, at.role)}"
        return Response(text, f"wrote: {what}. {offer.code} already fits")
    booked = f" {offer.code} is booked, so this ends that booking." if offer.state == OfferState.COMMITTED else ""
    if outlook.edge:
        trip = _trip(ctx, outlook.edge, at.role)
        text = f"{understood} That works: {trip}. Confirm, and everyone gets a new offer.{booked} {UNCHANGED}"
        note = (
            f"asks for a change: {what}. The agent tried it and found a trip for {aed(outlook.edge.landed_fils)}"
        )
    else:
        why = _obstacle(outlook, at.role)
        text = (
            f"{understood} No trip fits that right now: {why}. If you confirm, {offer.code} closes and the agent "
            f"keeps looking.{booked} {UNCHANGED}"
        )
        note = f"asks for a change: {what}. The agent tried it and found no trip: {why}"
    return Response(text, note, ProposalKind.CHANGE, changes, outlook.edge is not None)


def _trip(ctx: Ctx, edge: Edge, role: Role) -> str:
    pickup = f"{ctx.local(edge.pickup_start)} to {ctx.local(edge.pickup_end)}"
    delivery = f"{ctx.local(edge.delivery_start)} to {ctx.local(edge.delivery_end)}"
    return {
        Role.SUPPLIER: f"pickup {pickup}, {aed(edge.lot_price_fils)} for the lot",
        Role.RECIPIENT: f"delivery {delivery}, {aed(edge.landed_fils)} in total",
        Role.CARRIER: f"load {pickup}, deliver {delivery}, {aed(edge.carrier_quote_fils)} for the trip",
    }[role]


def _obstacle(outlook: Outlook, role: Role) -> str:
    if not outlook.blocked_by:
        return "there is no matching partner and vehicle"
    first = outlook.blocked_by[0]
    if first.code == Reason.NO_RECEIVING_WINDOW and role == Role.RECIPIENT:
        return first.message[0].lower() + first.message[1:]
    return OBSTACLES.get(first.code, "there is no matching partner and vehicle")


def suggest(ctx: Ctx, offer: Offer, answer: Message, response: Response, reader: str) -> Proposal:
    """Keep the suggestion next to the answer that shows it. A newer one replaces an older one."""
    for old in _open(ctx, offer):
        if old.org_id == ctx.actor.org_id:
            old.state, old.decided_at = ProposalState.DISMISSED, ctx.now
    proposal = Proposal(
        id=uuid.uuid4(),
        operation_id=ctx.op.id,
        message_id=answer.id,
        offer_id=offer.id,
        org_id=ctx.actor.org_id,
        role=ctx.actor.role,
        kind=response.kind,
        state=ProposalState.OPEN,
        terms_hash=offer.terms_hash,
        changes=response.changes,
        works=response.works,
        reader=reader,
        created_at=ctx.now,
    )
    ctx.session.add(proposal)
    ctx.session.flush()
    return proposal


def _open(ctx: Ctx, offer: Offer) -> list[Proposal]:
    query = select(Proposal).where(Proposal.offer_id == offer.id, Proposal.state == ProposalState.OPEN)
    return list(ctx.session.scalars(query))


def _mine(ctx: Ctx, proposal: Proposal) -> Offer:
    if ctx.actor is None or (proposal.org_id, proposal.role) != (ctx.actor.org_id, ctx.actor.role):
        raise NotFound("PROPOSAL_NOT_FOUND", "No such suggestion")
    return ctx.session.get(Offer, proposal.offer_id)


def confirm(ctx: Ctx, proposal: Proposal) -> Proposal:
    """The writer says: yes, that is what I meant. From here it is the same as using the buttons."""
    offer = _mine(ctx, proposal)
    if proposal.state == ProposalState.CONFIRMED:
        return proposal
    if proposal.state != ProposalState.OPEN:
        raise Conflict("PROPOSAL_CLOSED", "This suggestion was replaced or put aside")
    written = ctx.session.get(Message, ctx.session.get(Message, proposal.message_id).reply_to_id).body[:200]
    if proposal.kind == ProposalKind.ACCEPT:
        offers.decide(ctx, offer, Decision.ACCEPT, proposal.terms_hash, None)
    elif proposal.kind == ProposalKind.DECLINE:
        offers.decide(ctx, offer, Decision.DECLINE, proposal.terms_hash, written)
    elif proposal.kind == ProposalKind.CANCEL:
        offers.cancel(ctx, offer, written)
    else:
        _apply(ctx, offer, proposal.changes)
    _close(ctx, proposal, offer, ProposalState.CONFIRMED, f"{ctx.actor.name} confirmed it")
    return proposal


def _apply(ctx: Ctx, offer: Offer, changes: list[dict]) -> None:
    """Close the offer, change only this side's own facts, and let the agent plan again."""
    what = ", ".join(f"{c['label'].lower()} {c['after']} instead of {c['before']}" for c in changes)
    role = offers.reopen(ctx, offer, what)
    row = _row(ctx, offer, role)
    values = {c["field"]: _typed(c["field"], c["value"]) for c in changes}
    try:
        facts = _with(row, values)
    except ValidationError as err:
        raise Conflict("CHANGE_OUTDATED", "This no longer fits. Please write it again.") from err
    if role == Role.SUPPLIER:
        intake.confirm_lot(ctx, row, facts)
    elif role == Role.RECIPIENT:
        intake.confirm_demand(ctx, row, facts)
    elif row.state == SlotState.CONFIRMED:
        intake.change_slot(ctx, row, values)
    ctx.request_replan(f"{offer.code} changed by the {role}", urgent=True)


def dismiss(ctx: Ctx, proposal: Proposal) -> Proposal:
    """The writer says: no, that is not what I meant."""
    offer = _mine(ctx, proposal)
    if proposal.state == ProposalState.OPEN:
        _close(ctx, proposal, offer, ProposalState.DISMISSED, f"{ctx.actor.name} did not mean that")
        ctx.emit(
            "SUGGESTION_DISMISSED", proposal, f"{ctx.actor.name} did not mean that about {offer.code}",
            lot_id=offer.lot_id,
        )  # fmt: skip
    return proposal


def _close(ctx: Ctx, proposal: Proposal, offer: Offer, state: ProposalState, note: str) -> None:
    proposal.state, proposal.decided_at, proposal.decided_by = state, ctx.now, ctx.actor.user_id
    ctx.session.flush()
    if not any(p.kind in (ProposalKind.CANCEL, ProposalKind.CHANGE) for p in _open(ctx, offer)):
        cases.settle(ctx, CaseType.MESSAGE_NEEDS_ACTION, offer.id, note)
