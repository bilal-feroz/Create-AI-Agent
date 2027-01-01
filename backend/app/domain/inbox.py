"""Free-text replies. They are stored and answered, and never change an offer by themselves."""

import uuid

from sqlalchemy import select

from app.agent.extraction.draft import language_of
from app.agent.replies import Intent, Understanding
from app.domain import cases, messages, proposals
from app.domain.context import Ctx
from app.domain.enums import CaseType, OfferState, ProposalKind, Role
from app.domain.errors import NotFound
from app.persistence.models import Message, Offer, Proposal, User


def own_message(ctx: Ctx, message_id: uuid.UUID) -> Message:
    message = ctx.session.get(Message, message_id)
    mine = message is not None and message.operation_id == ctx.op.id and ctx.actor is not None
    if not mine or message.target_org_id != ctx.actor.org_id:
        raise NotFound("MESSAGE_NOT_FOUND", "No such message")
    return message


def acknowledge(ctx: Ctx, message: Message) -> Message:
    """Only says that someone read it."""
    if message.acknowledged_at is None:
        message.acknowledged_at, message.status = ctx.now, "ACKNOWLEDGED"
    return message


def offer_of(ctx: Ctx, message: Message) -> Offer | None:
    return ctx.session.get(Offer, message.offer_id) if message.offer_id else None


def unfinished(ctx: Ctx, offer: Offer) -> str | None:
    """Their last message about this offer, if the agent had to ask back what should change."""
    last = ctx.session.scalars(
        select(Message)
        .join(User, User.id == Message.sender_id)
        .where(Message.offer_id == offer.id, Message.template == "reply", User.organization_id == ctx.actor.org_id)
        .order_by(Message.created_at.desc(), Message.recorded_at.desc())
        .limit(1)
    ).one_or_none()
    if last is None or last.classification != Intent.CHANGE:
        return None
    suggested = (
        select(Proposal.id).join(Message, Message.id == Proposal.message_id).where(Message.reply_to_id == last.id)
    )
    return None if ctx.session.scalar(suggested) else last.body


def reply(ctx: Ctx, message: Message, text: str, read: Understanding) -> Message:
    acknowledge(ctx, message)
    offer = offer_of(ctx, message)
    written = Message(
        id=uuid.uuid4(),
        operation_id=ctx.op.id,
        sender_id=ctx.actor.user_id,
        offer_id=message.offer_id,
        reply_to_id=message.id,
        template="reply",
        body=text,
        status="SENT_IN_APP",
        classification=read.intent,
        created_at=ctx.now,
    )
    ctx.session.add(written)
    ctx.session.flush()
    about = f" about {offer.code}" if offer else ""
    lot_id = offer.lot_id if offer else None
    ctx.emit("REPLY_RECEIVED", written, f"{ctx.actor.name} wrote{about}", lot_id=lot_id)

    response = proposals.respond(ctx, offer, read, language_of(text))
    answer = messages.send(ctx, "reply_info", ctx.actor.org_id, offer, reply_to=written.id, text=response.text)
    ctx.session.flush()
    waits = f". Waiting for {ctx.actor.name} to confirm" if response.kind else ""
    agent = ctx.as_agent()
    agent.emit(
        "REPLY_UNDERSTOOD", answer, f"{ctx.actor.name} {response.note}{waits}",
        lot_id=lot_id, intent=read.intent, reader=read.reader,
    )  # fmt: skip
    if response.kind is None:
        return written
    proposals.suggest(ctx, offer, answer, response, read.reader)
    booked = offer.state == OfferState.COMMITTED
    if response.kind == ProposalKind.CANCEL or (response.kind == ProposalKind.CHANGE and booked):
        wish = "cancel" if response.kind == ProposalKind.CANCEL else "change"
        cases.open_case(
            agent, CaseType.MESSAGE_NEEDS_ACTION, offer, lot_id=offer.lot_id, role=Role.COORDINATOR,
            summary=f"{ctx.actor.name} may want to {wish} {offer.code}, but has not confirmed it",
            suggestion="Nothing to do if they confirm. Otherwise ask them what they meant",
        )  # fmt: skip
    return written
