"""Messages between the agent and people, and the cases people have to settle."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.agent.reply_reader import understand
from app.api import schemas as v
from app.api.access import Ack, CurrentUser, answered_before, operation_of, read, write
from app.api.limits import once_more
from app.api.views import SnapshotBuilder
from app.config import get_settings
from app.domain import asks, inbox, intake, proposals, resolution
from app.domain.errors import TooMany
from app.domain.facts import Text
from app.persistence.models import Ask, ExceptionCase, Message, Proposal

router = APIRouter(tags=["people"])


class ReplyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class AnswerInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    yes: bool


class ResolveInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: Text
    disposition: Literal["RETURNED_TO_SUPPLIER", "STORED", "SENT_TO_RECYCLING", "DISPOSED", "OTHER"] | None = None


@router.get("/operations/{operation_id}/messages")
def messages(operation_id: uuid.UUID, who: CurrentUser) -> list[v.MessageView]:
    with read(who, operation_id) as view:
        return SnapshotBuilder(view).messages()


@router.post("/messages/{message_id}/reply")
def reply(message_id: uuid.UUID, body: ReplyInput, request: Request, who: CurrentUser) -> Ack:
    """Free text. Stored and answered with what the agent understood. Nothing changes until that is confirmed."""
    operation_id = operation_of(Message, message_id, "message")
    with read(who, operation_id) as view:
        if before := answered_before(request, view, body):
            return before
        ctx = view.ctx()
        offer = inbox.offer_of(ctx, inbox.own_message(ctx, message_id))
        at = proposals.situation(ctx, offer) if offer else None
        earlier = inbox.unfinished(ctx, offer) if at else None
    # Reading can call an outside model, so no database lock is held here.
    text = f"{earlier}\n{body.text}" if earlier else body.text
    understood = understand(text, at, use_model=at is not None and _may_use_model(request))

    def action(ctx):
        return inbox.reply(ctx, inbox.own_message(ctx, message_id), body.text, understood)

    return write(request, who, operation_id, body, action)


def _may_use_model(request: Request) -> bool:
    """Someone who has used up their share still gets an answer, from the fixed rules."""
    settings = get_settings()
    if settings.llm_mode != "live":
        return False
    try:
        once_more(request, "reading", settings.llm_readings_per_visitor, "")
    except TooMany:
        return False
    return True


@router.post("/proposals/{proposal_id}/confirm")
def confirm(proposal_id: uuid.UUID, request: Request, who: CurrentUser) -> Ack:
    """Yes, that is what I meant. This counts like the buttons on the offer."""

    def action(ctx):
        return proposals.confirm(ctx, intake.fetch(ctx, Proposal, proposal_id, "proposal"))

    return write(request, who, operation_of(Proposal, proposal_id, "proposal"), None, action)


@router.post("/proposals/{proposal_id}/dismiss")
def dismiss(proposal_id: uuid.UUID, request: Request, who: CurrentUser) -> Ack:
    def action(ctx):
        return proposals.dismiss(ctx, intake.fetch(ctx, Proposal, proposal_id, "proposal"))

    return write(request, who, operation_of(Proposal, proposal_id, "proposal"), None, action)


@router.post("/asks/{ask_id}/answer")
def answer(ask_id: uuid.UUID, body: AnswerInput, request: Request, who: CurrentUser) -> Ack:
    """Yes or no to one small change the agent asks for. A yes is not a booking: a full offer follows."""

    def action(ctx):
        return asks.answer(ctx, intake.fetch(ctx, Ask, ask_id, "question"), body.yes)

    return write(request, who, operation_of(Ask, ask_id, "question"), body, action)


@router.get("/operations/{operation_id}/exceptions")
def exceptions(operation_id: uuid.UUID, who: CurrentUser) -> list[v.CaseView]:
    with read(who, operation_id) as view:
        view.require_overseer()
        return SnapshotBuilder(view).cases()


@router.post("/exceptions/{case_id}/resolve")
def resolve(case_id: uuid.UUID, body: ResolveInput, request: Request, who: CurrentUser) -> Ack:
    def action(ctx):
        case = intake.fetch(ctx, ExceptionCase, case_id, "case")
        return resolution.resolve(ctx, case, body.note, body.disposition)

    return write(request, who, operation_of(ExceptionCase, case_id, "case"), body, action)
