"""Lots, needs and vehicle slots. Text becomes a draft. Only its owner can confirm it."""

import hashlib
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.agent.extraction import Day, DayUsedUp, read_text
from app.api import schemas as v
from app.api.access import Ack, CurrentUser, answered_before, operation_of, read, write
from app.api.limits import once_more
from app.api.views import submission_view
from app.config import get_settings
from app.domain import intake
from app.domain.enums import Role
from app.domain.errors import Conflict, Forbidden, Invalid, NotFound, TooMany
from app.domain.facts import DemandFacts, LotFacts, SlotFacts, Text
from app.persistence.models import CarrierSlot, Demand, MaterialLot, RawSubmission

router = APIRouter(tags=["intake"])

SubmittedText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class NewRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Text
    # Leave empty to fill in the form by hand.
    text: SubmittedText | None = None


class NewPhoto(BaseModel):
    """A photo of leftovers. The web app makes it smaller first, which also removes the place it was taken."""

    model_config = ConfigDict(extra="forbid")
    media_type: Literal["image/jpeg", "image/png", "image/webp"]
    # Base64. About 1.9 MB of image.
    data: Annotated[str, StringConstraints(min_length=100, max_length=2_500_000)]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""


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


@router.post("/operations/{operation_id}/photos", status_code=201)
def submit_photo(operation_id: uuid.UUID, body: NewPhoto, request: Request, who: CurrentUser) -> Ack:
    """One draft lot for each kind of item in the photo. The answer names the first one."""
    from app.agent.extraction import photo

    settings = get_settings()
    with read(who, operation_id) as view:
        if view.actor.role != Role.SUPPLIER:
            raise Forbidden("ROLE_NOT_ALLOWED", "Only a supplier can do this")
        if before := answered_before(request, view, body):
            return before
        day = Day(view.op.starts_at.date(), view.op.timezone)
    if settings.llm_mode != "live":
        raise Conflict("NO_MODEL", "This server has no model to read photos. Write a message or fill in the form.")
    raw = photo.decode(body.media_type, body.data)
    if raw is None:
        raise Invalid("NOT_AN_IMAGE", "This file is not a JPEG, PNG or WebP image")
    busy = "You have sent many messages in the last hour. Fill in the form, or try again later."
    once_more(request, "reading", settings.llm_readings_per_visitor, busy)
    try:
        found = photo.read_photo(body.media_type, body.data, body.note, day)
    except DayUsedUp as err:
        full = "The model has read its limit for today. Write a message or fill in the form."
        raise TooMany("MODEL_LIMIT_REACHED", full) from err
    if found is None:
        raise Conflict("PHOTO_NOT_READ", "The photo could not be read right now. Try again, or fill in the form.")
    if not found:
        raise Invalid("NOTHING_FOUND", "I see nothing in this photo that could be reused. Try another photo.")
    items, sha256 = [(f.title, f.draft) for f in found], hashlib.sha256(raw).hexdigest()

    def action(ctx):
        return intake.create_lots_from_photo(ctx, body.note, items, sha256)

    return write(request, who, operation_id, body, action)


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
