"""Lots, needs and vehicle slots. Text becomes a draft. Only its owner can confirm it."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.agent.extraction import Day, read_text
from app.api import schemas as v
from app.api.access import Ack, CurrentUser, answered_before, operation_of, read, write
from app.api.limits import once_more
from app.api.views import submission_view
from app.config import get_settings
from app.domain import intake
from app.domain.enums import Role
from app.domain.errors import Forbidden, NotFound
from app.domain.facts import DemandFacts, LotFacts, SlotFacts, Text
from app.persistence.models import CarrierSlot, Demand, MaterialLot, RawSubmission

router = APIRouter(tags=["intake"])

SubmittedText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class NewRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Text
    # Leave empty to fill in the form by hand.
    text: SubmittedText | None = None


class ConfirmLot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    facts: LotFacts


class ConfirmDemand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    facts: DemandFacts


class ConfirmSlot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int


def _submit(request, who, operation_id: uuid.UUID, body: NewRecord, kind: str, role: Role, create) -> Ack:
    with read(who, operation_id) as view:
        if view.actor.role != role:
            raise Forbidden("ROLE_NOT_ALLOWED", f"Only a {role} can do this")
        if before := answered_before(request, view, body):
            return before
        day = Day(view.op.starts_at.date(), view.op.timezone)
    # Reading can call an outside model, so no database lock is held here.
    draft = None
    if body.text:
        settings = get_settings()
        if settings.llm_mode == "live":
            busy = "You have sent many messages in the last hour. Fill in the form, or try again later."
            once_more(request, "reading", settings.llm_readings_per_visitor, busy)
        draft = read_text(kind, body.text, day)

    def action(ctx):
        saved = intake.record_submission(ctx, kind, body.text, draft) if draft else None
        return create(ctx, body.title, submission_id=saved.id if saved else None)

    return write(request, who, operation_id, body, action)


@router.post("/operations/{operation_id}/lots", status_code=201)
def submit_lot(operation_id: uuid.UUID, body: NewRecord, request: Request, who: CurrentUser) -> Ack:
    return _submit(request, who, operation_id, body, "lot", Role.SUPPLIER, intake.create_lot)


@router.post("/operations/{operation_id}/demands", status_code=201)
def submit_demand(operation_id: uuid.UUID, body: NewRecord, request: Request, who: CurrentUser) -> Ack:
    return _submit(request, who, operation_id, body, "demand", Role.RECIPIENT, intake.create_demand)


@router.post("/operations/{operation_id}/carrier-slots", status_code=201)
def submit_slot(operation_id: uuid.UUID, body: SlotFacts, request: Request, who: CurrentUser) -> Ack:
    return write(request, who, operation_id, body, lambda ctx: intake.create_slot(ctx, body))


@router.post("/lots/{lot_id}/confirm")
def confirm_lot(lot_id: uuid.UUID, body: ConfirmLot, request: Request, who: CurrentUser) -> Ack:
    def action(ctx):
        return intake.confirm_lot(ctx, intake.fetch(ctx, MaterialLot, lot_id, "lot"), body.facts, body.version)

    return write(request, who, operation_of(MaterialLot, lot_id, "lot"), body, action)


@router.post("/demands/{demand_id}/confirm")
def confirm_demand(demand_id: uuid.UUID, body: ConfirmDemand, request: Request, who: CurrentUser) -> Ack:
    def action(ctx):
        return intake.confirm_demand(ctx, intake.fetch(ctx, Demand, demand_id, "need"), body.facts, body.version)

    return write(request, who, operation_of(Demand, demand_id, "need"), body, action)


@router.post("/carrier-slots/{slot_id}/confirm")
def confirm_slot(slot_id: uuid.UUID, body: ConfirmSlot, request: Request, who: CurrentUser) -> Ack:
    def action(ctx):
        return intake.confirm_slot(ctx, intake.fetch(ctx, CarrierSlot, slot_id, "slot"), body.version)

    return write(request, who, operation_of(CarrierSlot, slot_id, "slot"), body, action)


@router.get("/submissions/{submission_id}")
def get_submission(submission_id: uuid.UUID, who: CurrentUser) -> v.SubmissionView:
    with read(who, operation_of(RawSubmission, submission_id, "submission")) as view:
        row = view.session.get(RawSubmission, submission_id)
        if not view.oversees and row.actor_id != view.actor.user_id:
            raise NotFound("SUBMISSION_NOT_FOUND", "No such submission")
        return submission_view(row)
