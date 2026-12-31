"""Messages between the agent and people, and the cases people have to settle."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.api import schemas as v
from app.api.access import Ack, CurrentUser, operation_of, read, write
from app.api.views import SnapshotBuilder
from app.domain import inbox, intake, resolution
from app.domain.facts import Text
from app.persistence.models import ExceptionCase, Message

router = APIRouter(tags=["people"])


class ReplyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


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
    """Free text. It is stored and answered, and never counts as consent or cancellation."""

    def action(ctx):
        return inbox.reply(ctx, inbox.own_message(ctx, message_id), body.text)

    return write(request, who, operation_of(Message, message_id, "message"), body, action)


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
