"""What the agent does for each kind of queued task."""

from collections.abc import Callable

from app.domain import asks, custody, messages, offers, operations
from app.domain.context import Ctx
from app.domain.enums import ActorKind, OfferState, ShipmentState, TaskType
from app.persistence.models import Ask, Offer, OutboxTask, Shipment

Handler = Callable[[Ctx, OutboxTask], None]


def commit_offer(ctx: Ctx, task: OutboxTask) -> None:
    offers.commit(ctx, ctx.session.get(Offer, task.entity_id))


def expire_offer(ctx: Ctx, task: OutboxTask) -> None:
    offers.expire(ctx, ctx.session.get(Offer, task.entity_id))


def expire_ask(ctx: Ctx, task: OutboxTask) -> None:
    asks.expire(ctx, ctx.session.get(Ask, task.entity_id))


def remind_acceptances(ctx: Ctx, task: OutboxTask) -> None:
    offer = ctx.session.get(Offer, task.entity_id)
    if offer.state != OfferState.PENDING_ACCEPTANCES or ctx.now >= offer.expires_at:
        return
    signed = offers.acceptances(ctx, offer)
    for role, org_id in offers.party_orgs(ctx, offer).items():
        if role not in signed:
            messages.send(ctx, "reminder", org_id, offer)


def prepare_pickup(ctx: Ctx, task: OutboxTask) -> None:
    shipment = ctx.session.get(Shipment, task.entity_id)
    if shipment.state != ShipmentState.READY_FOR_PICKUP:
        return
    offer = ctx.session.get(Offer, shipment.offer_id)
    orgs = offers.party_orgs(ctx, offer)
    for role in ("supplier", "carrier"):
        messages.send(ctx, f"pickup_{role}", orgs[role], offer)
    ctx.emit(
        "PICKUP_PREPARED", shipment, f"Pickup details sent for lot {offer.terms['lot']}",
        lot_id=shipment.lot_id,
    )  # fmt: skip


def check_pickup(ctx: Ctx, task: OutboxTask) -> None:
    shipment = ctx.session.get(Shipment, task.entity_id)
    offer = ctx.session.get(Offer, shipment.offer_id)
    # The closing time may have moved since this was queued. Then a later check is waiting as well.
    if shipment.state == ShipmentState.READY_FOR_PICKUP and ctx.now > offers.latest_pickup(ctx, offer):
        custody.pickup_missed(ctx, shipment, offer)


def check_receipt(ctx: Ctx, task: OutboxTask) -> None:
    shipment = ctx.session.get(Shipment, task.entity_id)
    if shipment.state in (ShipmentState.IN_CUSTODY, ShipmentState.DELIVERED_PENDING_RECEIPT):
        custody.receipt_overdue(ctx, shipment, ctx.session.get(Offer, shipment.offer_id))


def close_clearance(ctx: Ctx, task: OutboxTask) -> None:
    operations.close_clearance(ctx)


# REPLAN is not here: the worker computes it before taking the operation lock.
HANDLERS: dict[TaskType, tuple[ActorKind, Handler]] = {
    TaskType.COMMIT_OFFER: (ActorKind.AGENT, commit_offer),
    TaskType.PREPARE_PICKUP: (ActorKind.AGENT, prepare_pickup),
    TaskType.EXPIRE_OFFER: (ActorKind.TIMER, expire_offer),
    TaskType.EXPIRE_ASK: (ActorKind.TIMER, expire_ask),
    TaskType.REMIND_ACCEPTANCES: (ActorKind.TIMER, remind_acceptances),
    TaskType.CHECK_PICKUP: (ActorKind.TIMER, check_pickup),
    TaskType.CHECK_RECEIPT: (ActorKind.TIMER, check_receipt),
    TaskType.CLOSE_CLEARANCE: (ActorKind.TIMER, close_clearance),
}
