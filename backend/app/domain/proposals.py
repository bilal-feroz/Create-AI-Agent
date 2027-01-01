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
from app.domain import cases, changes, messages, offers
from app.domain.context import Ctx
from app.domain.enums import (
    CaseType,
    Decision,
    OfferState,
    ProposalKind,
    ProposalState,
    Role,
)
from app.domain.errors import Conflict, NotFound
from app.domain.reasons import Reason
from app.domain.wording import NO_PARTNER, OBSTACLES, WHOM, YOU, Words
from app.persistence.models import CarrierSlot, Demand, MaterialLot, Message, Offer, Proposal
from app.planner.feasibility import aed

ENGLISH = Words()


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


def _terms(ctx: Ctx, offer: Offer, role: Role, words: Words = ENGLISH) -> dict[Topic, str]:
    """The offer as this side may see it."""
    values = {**messages.facts(ctx, offer), "vehicle": offer.terms["vehicle"]}
    topics = [t for t in Topic if t not in (Topic.OTHER, Topic.COST)]
    return {**{t: words.say(t, **values) for t in topics}, Topic.COST: words.say(f"{Topic.COST}_{role}", **values)}


def _standing(ctx: Ctx, offer: Offer, role: Role, words: Words = ENGLISH) -> str:
    if offer.state == OfferState.COMMITTED:
        name = "booked"
    elif offer.state not in offers.OPEN:
        name = "closed"
    elif role in offers.acceptances(ctx, offer):
        name = "accepted"
    else:
        name = "waiting"
    return words.say(name, code=offer.code, until=ctx.local(offer.expires_at))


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
        due=local(offer.delivery_start if role == Role.RECIPIENT else offer.pickup_start),
    )


def respond(ctx: Ctx, offer: Offer | None, read: Understanding, language: str = "en") -> Response:
    words, role = Words(language), ctx.actor.role
    at = situation(ctx, offer) if offer else None
    if at is None:
        return Response(words.say("seen", "unchanged"), "sent a message")
    if read.intent == Intent.QUESTION:
        return _answer(ctx, offer, role, read.topic, words)
    if not offers.can_undo(ctx, offer):
        return _too_late(ctx, offer, read.intent, words)

    answered = role in offers.acceptances(ctx, offer)
    waiting = offer.state == OfferState.PENDING_ACCEPTANCES and not answered and ctx.now < offer.expires_at
    standing = _standing(ctx, offer, role, words)
    if read.intent == Intent.ACCEPT:
        if not waiting:
            return Response(f"{standing} {words.say('nothing_to_do')}", "agrees")
        text = words.say("accept", "unchanged", code=offer.code, terms=_shown(ctx, offer, role, words))
        return Response(text, "seems to accept it", ProposalKind.ACCEPT)
    if read.intent == Intent.DECLINE and waiting:
        text = words.say("decline", "unchanged", code=offer.code)
        return Response(text, "seems to refuse it", ProposalKind.DECLINE)
    if read.intent in (Intent.CANCEL, Intent.DECLINE):
        text = words.say("cancel", "unchanged", code=offer.code)
        return Response(text, "may want to cancel it", ProposalKind.CANCEL)
    if read.intent == Intent.CHANGE:
        return _change(ctx, offer, at, read, words)
    if read.intent == Intent.NOTED:
        return Response(f"{words.say('thanks')} {standing}", "sent thanks or a short note")
    return Response(words.say("unclear", "unchanged", "other_words"), "wrote something unclear")


# The facts that decide whether someone wants the offer.
_SHOWN = {
    Role.SUPPLIER: (Topic.PICKUP_TIME, Topic.COST),
    Role.RECIPIENT: (Topic.DELIVERY_TIME, Topic.COST),
    Role.CARRIER: (Topic.PICKUP_TIME, Topic.DELIVERY_TIME, Topic.COST),
}


def _shown(ctx: Ctx, offer: Offer, role: Role, words: Words) -> str:
    terms = _terms(ctx, offer, role, words)
    return " ".join(terms[t] for t in _SHOWN[role])


def _answer(ctx: Ctx, offer: Offer, role: Role, topic: Topic, words: Words) -> Response:
    standing = _standing(ctx, offer, role, words)
    if topic == Topic.OTHER:
        return Response(f"{words.say('only_this_offer')} {standing}", "asked something the agent cannot answer")
    text = _terms(ctx, offer, role, words)[topic]
    return Response(f"{text} {standing}", f"asked about the {topic.replace('_', ' ')}")


def _too_late(ctx: Ctx, offer: Offer, intent: Intent, words: Words) -> Response:
    if offer.state != OfferState.COMMITTED:
        return Response(words.say("offer_over", code=offer.code), "wrote about a closed offer")
    said = ["handover"]
    if intent in (Intent.CANCEL, Intent.CHANGE, Intent.DECLINE):
        cases.open_case(
            ctx, CaseType.MESSAGE_NEEDS_ACTION, offer, lot_id=offer.lot_id, role=Role.COORDINATOR,
            summary=f"{ctx.actor.name} wants to change {offer.code} after the handover started",
            suggestion="Read the message and call them",
        )  # fmt: skip
        said.append("told")
    return Response(words.say(*said), "wrote during the handover")


def _change(ctx: Ctx, offer: Offer, at: Situation, read: Understanding, words: Words) -> Response:
    values = {name: changes.typed(name, r.value) for name, r in read.changes.items()}
    values = {name: value for name, value in values.items() if value != at.current[name]}
    if not values:
        text = words.say("what_changes", "unchanged", "which_value")
        return Response(text, "asks for a change, but not which")
    wanted = [changes.record(ctx, name, at.current[name], value) for name, value in values.items()]
    what = changes.in_words(wanted)
    understood = words.say("understood", what=words.in_words(wanted))
    unchanged = words.say("unchanged")
    row = _row(ctx, offer, at.role)
    try:
        changes.merged(row, values)
    except ValidationError:
        fix, others = words.say("check"), [n for n in CHANGEABLE[at.role][:2] if n not in values]
        if at.role == Role.CARRIER:
            fix = words.say("vehicle_free", start=ctx.local(row.block_start), end=ctx.local(row.block_end))
        elif len(others) == 1:
            now = changes.shown(ctx, others[0], at.current[others[0]])
            fix = words.say("still", label=words.label(others[0]), now=now)
        text = f"{understood} {words.say('does_not_add_up')} {fix} {unchanged}"
        return Response(text, f"asks for {what}. The agent asked back, because that alone does not add up")
    if at.role == Role.RECIPIENT and (row.reserved_quantity > offer.quantity or row.fulfilled_quantity):
        return Response(f"{understood} {words.say('split')}", "asks for a change to a split need")

    outlook = try_out(ctx.session, ctx.op, ctx.policy, ctx.now, offer, at.role, values)
    if outlook.fits_now:
        rest = f"{_shown(ctx, offer, at.role, words)} {_standing(ctx, offer, at.role, words)}"
        text = f"{understood} {words.say('already_fits', code=offer.code)} {rest}"
        return Response(text, f"wrote: {what}. {offer.code} already fits")
    after = [words.say("ends_booking", code=offer.code)] if offer.state == OfferState.COMMITTED else []
    if outlook.edge:
        said = words.say("works", trip=changes.trip(ctx, outlook.edge, at.role, words))
        note = (
            f"asks for a change: {what}. The agent tried it and found a trip for {aed(outlook.edge.landed_fils)}"
        )
    else:
        then = words.say("keeps_looking", code=offer.code)
        note = f"asks for a change: {what}. The agent tried it and found no trip: {_obstacle(outlook, at.role)}"
        if gap := outlook.gap:
            whom = words.pick(YOU if gap.org_id == str(ctx.actor.org_id) else WHOM[gap.role])
            then = words.say("asks_someone", code=offer.code, whom=whom)
            note += ". One small change would help"
        said = words.say("no_trip", why=_obstacle(outlook, at.role, words), then=then)
    text = " ".join([understood, said, *after, unchanged])
    return Response(text, note, ProposalKind.CHANGE, wanted, outlook.edge is not None)


def _obstacle(outlook: Outlook, role: Role, words: Words = ENGLISH) -> str:
    if not outlook.blocked_by:
        return words.pick(NO_PARTNER)
    first = outlook.blocked_by[0]
    if first.code == Reason.NO_RECEIVING_WINDOW and role == Role.RECIPIENT and not words.arabic:
        return first.message[0].lower() + first.message[1:]
    return words.pick(OBSTACLES.get(first.code, NO_PARTNER))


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


def _apply(ctx: Ctx, offer: Offer, wanted: list[dict]) -> None:
    """Close the offer, change only this side's own facts, and let the agent plan again."""
    role = offers.reopen(ctx, offer, changes.in_words(wanted))
    changes.apply(ctx, role, _row(ctx, offer, role), wanted)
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
