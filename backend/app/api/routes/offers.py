import uuid
from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

from app.api import schemas as v
from app.api.access import Ack, CurrentUser, operation_of, read, write
from app.api.views import SnapshotBuilder
from app.domain import intake, offers
from app.domain.enums import Decision, Role
from app.domain.errors import Forbidden, NotFound
from app.domain.facts import Text
from app.persistence.models import Offer

router = APIRouter(tags=["offers"])

TermsHash = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class DecisionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Decision
    # Proves which exact terms were on the screen.
    terms_hash: TermsHash
    reason: Text | None = None

    @model_validator(mode="after")
    def say_why(self):
        if self.decision == Decision.DECLINE and not self.reason:
            raise ValueError("give a reason when declining")
        return self


class CancelInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Text


def _offer(ctx, offer_id: uuid.UUID) -> Offer:
    return intake.fetch(ctx, Offer, offer_id, "offer")


@router.get("/operations/{operation_id}/offers")
def list_offers(operation_id: uuid.UUID, who: CurrentUser) -> list[v.OfferView]:
    with read(who, operation_id) as view:
        build = SnapshotBuilder(view)
        return [build.offer(o) for o in build.offers.values() if build.mine_offer(o)]


@router.get("/offers/{offer_id}")
def get_offer(offer_id: uuid.UUID, who: CurrentUser) -> v.OfferView:
    with read(who, operation_of(Offer, offer_id, "offer")) as view:
        build = SnapshotBuilder(view)
        offer = build.offers[offer_id]
        if not build.mine_offer(offer):
            raise NotFound("OFFER_NOT_FOUND", "No such offer")
        return build.offer(offer)


@router.post("/offers/{offer_id}/decision")
def decide(offer_id: uuid.UUID, body: DecisionInput, request: Request, who: CurrentUser) -> Ack:
    """Accept or decline as the supplier, recipient or carrier of this offer."""

    def action(ctx):
        ctx.require_role(Role.SUPPLIER, Role.RECIPIENT, Role.CARRIER)
        return offers.decide(ctx, _offer(ctx, offer_id), body.decision, body.terms_hash, body.reason)

    return write(request, who, operation_of(Offer, offer_id, "offer"), body, action)


@router.post("/offers/{offer_id}/review")
def review(offer_id: uuid.UUID, body: DecisionInput, request: Request, who: CurrentUser) -> Ack:
    """Approve or refuse a cost above the automatic limit. Hard limits still apply."""

    def action(ctx):
        if ctx.actor.role != Role.REVIEWER:
            raise Forbidden("ROLE_NOT_ALLOWED", "Only the reviewer can do this")
        return offers.decide(ctx, _offer(ctx, offer_id), body.decision, body.terms_hash, body.reason)

    return write(request, who, operation_of(Offer, offer_id, "offer"), body, action)


@router.post("/offers/{offer_id}/cancel")
def cancel(offer_id: uuid.UUID, body: CancelInput, request: Request, who: CurrentUser) -> Ack:
    """Pull out before pickup. The agent then looks for another option by itself."""

    def action(ctx):
        return offers.cancel(ctx, _offer(ctx, offer_id), body.reason)

    return write(request, who, operation_of(Offer, offer_id, "offer"), body, action)
