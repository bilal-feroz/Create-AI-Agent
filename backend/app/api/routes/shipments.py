import uuid
from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.api import schemas as v
from app.api.access import Ack, CurrentUser, operation_of, read, write
from app.api.views import SnapshotBuilder
from app.domain import custody, intake
from app.domain.enums import Condition
from app.domain.facts import Text
from app.persistence.models import Shipment

router = APIRouter(tags=["shipments"])

Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=20)]
Count = Annotated[int, Field(ge=0, le=1_000_000, strict=True)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class PickupInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Code
    lot_code: Text
    quantity: Count
    note: Note | None = None


class DeliveryInput(PickupInput):
    condition: Condition | None = None
    procurement_reference: Text | None = None
    intended_use: Text | None = None


class InstalledInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: Text


@router.get("/operations/{operation_id}/shipments")
def list_shipments(operation_id: uuid.UUID, who: CurrentUser) -> list[v.ShipmentView]:
    with read(who, operation_id) as view:
        build = SnapshotBuilder(view)
        mine = [x for x in build.shipments.values() if build.mine_offer(build.offers[x.offer_id])]
        return [build.shipment(x) for x in mine]


@router.post("/shipments/{shipment_id}/pickup-attestation")
def pickup(shipment_id: uuid.UUID, body: PickupInput, request: Request, who: CurrentUser) -> Ack:
    """Supplier and carrier each confirm separately. Custody moves only when both have."""

    def action(ctx):
        shipment = intake.fetch(ctx, Shipment, shipment_id, "shipment")
        return custody.attest_pickup(ctx, shipment, **body.model_dump())

    return write(request, who, operation_of(Shipment, shipment_id, "shipment"), body, action)


@router.post("/shipments/{shipment_id}/delivery-attestation")
def delivery(shipment_id: uuid.UUID, body: DeliveryInput, request: Request, who: CurrentUser) -> Ack:
    """Carrier and recipient each confirm separately. Reuse counts only when both agree."""

    def action(ctx):
        shipment = intake.fetch(ctx, Shipment, shipment_id, "shipment")
        return custody.attest_delivery(ctx, shipment, **body.model_dump())

    return write(request, who, operation_of(Shipment, shipment_id, "shipment"), body, action)


@router.post("/shipments/{shipment_id}/installed-attestation")
def installed(shipment_id: uuid.UUID, body: InstalledInput, request: Request, who: CurrentUser) -> Ack:
    def action(ctx):
        shipment = intake.fetch(ctx, Shipment, shipment_id, "shipment")
        return custody.attest_installed(ctx, shipment, note=body.note)

    return write(request, who, operation_of(Shipment, shipment_id, "shipment"), body, action)
