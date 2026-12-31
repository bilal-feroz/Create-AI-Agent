"""Free-text replies. They are stored and answered, and never change an offer or a shipment."""

import uuid

from app.agent.replies import ANSWERS, classify
from app.domain import cases, messages
from app.domain.context import Ctx
from app.domain.enums import CaseType, OfferState, Role
from app.domain.errors import NotFound
from app.domain.offers import OPEN
from app.persistence.models import Message, Offer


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


def reply(ctx: Ctx, message: Message, text: str) -> Message:
    acknowledge(ctx, message)
    label = classify(text)
    offer = ctx.session.get(Offer, message.offer_id) if message.offer_id else None
    answer = Message(
        id=uuid.uuid4(),
        operation_id=ctx.op.id,
        sender_id=ctx.actor.user_id,
        offer_id=message.offer_id,
        reply_to_id=message.id,
        template="reply",
        body=text,
        status="SENT_IN_APP",
        classification=label,
        created_at=ctx.now,
    )
    ctx.session.add(answer)
    ctx.session.flush()
    about = f" about {offer.code}" if offer else ""
    ctx.emit(
        "REPLY_RECEIVED", answer, f"{ctx.actor.name} replied{about}. Nothing was changed.",
        lot_id=offer.lot_id if offer else None, classification=label,
    )  # fmt: skip
    if label == "possible_cancellation" and offer and offer.state in (*OPEN, OfferState.COMMITTED):
        cases.open_case(
            ctx, CaseType.MESSAGE_NEEDS_ACTION, offer, lot_id=offer.lot_id, role=Role.COORDINATOR,
            summary=f"{ctx.actor.name} may want to cancel {offer.code}, but has not cancelled it",
            suggestion="Ask them to use the cancel button if they mean it",
        )  # fmt: skip
    messages.send(ctx, "reply_info", ctx.actor.org_id, offer, reply_to=answer.id, text=ANSWERS[label])
    return answer
