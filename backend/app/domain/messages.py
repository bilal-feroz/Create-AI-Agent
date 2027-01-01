"""Messages the agent sends to participants. Facts are filled in from stored records only."""

import uuid

from app.domain.context import Ctx
from app.integrations.transport import transport
from app.persistence.models import Message, Offer
from app.planner.feasibility import aed

TEMPLATES = {
    "offer_supplier": (
        "Offer {code}: {quantity} × {item} (lot {lot}) for {lot_price}. Pickup {pickup} at {gate}. "
        "Please confirm the lot is still available and released. Answer by {expires}."
    ),
    "offer_recipient": (
        "Offer {code}: {quantity} × {item} for {reference}. Landed cost {landed} "
        "(item {lot_price}, transport {quote}). Delivery {delivery} at {destination}. Answer by {expires}."
    ),
    "offer_carrier": (
        "Job {code}: move lot {lot}, {mass} kg, on slot {slot}. Load {pickup} at {gate}, "
        "deliver {delivery} at {destination}. Quote {quote}. Answer by {expires}."
    ),
    "offer_review": "Offer {code} costs {landed}, above the automatic limit. Please approve or refuse it.",
    "reminder": "Offer {code} still needs your answer. It expires at {expires}.",
    "expired": "Offer {code} expired at {expires} before everyone answered. Nothing was booked.",
    "closed": "Offer {code} is closed: {reason}. Any earlier acceptance or code for it no longer works.",
    "committed": "Offer {code} is confirmed by everyone. Pickup {pickup} at {gate}, delivery {delivery}.",
    "pickup_supplier": (
        "Prepare lot {lot} for pickup {pickup} at {gate}. Put the pickup code from your screen on the lot."
    ),
    "pickup_carrier": (
        "Collect lot {lot} {pickup} at {gate}. Read the pickup code from the lot when loading is finished."
    ),
    "in_custody": "Lot {lot} left {gate} at {now}. Expected delivery {delivery}.",
    "received": "Lot {lot} was received and its next use is confirmed against {reference}.",
    "reply_info": "{text}",
    "ask": "{text} Nothing changes unless you say yes. Answer by {expires}.",
    "ask_closed": "You do not have to answer the question about lot {lot} any more: {reason}.",
}


def facts(ctx: Ctx, offer: Offer) -> dict[str, object]:
    terms = offer.terms

    return {
        "code": offer.code,
        "quantity": offer.quantity,
        "item": terms["item"],
        "lot": terms["lot"],
        "gate": terms["gate"],
        "slot": terms["slot"],
        "destination": terms["destination"],
        "reference": terms["procurement_reference"],
        "mass": f"{offer.mass_g / 1000:g}",
        "lot_price": aed(offer.lot_price_fils),
        "quote": aed(offer.carrier_quote_fils),
        "landed": aed(offer.landed_cost_fils),
        "pickup": f"{ctx.local(offer.pickup_start)} to {ctx.local(offer.pickup_end)}",
        "delivery": f"{ctx.local(offer.delivery_start)} to {ctx.local(offer.delivery_end)}",
        "expires": ctx.local(offer.expires_at),
        "now": ctx.local(ctx.now),
    }


def send(
    ctx: Ctx,
    template: str,
    org_id: uuid.UUID | None,
    offer: Offer | None = None,
    reply_to: uuid.UUID | None = None,
    **extra,
) -> Message:
    values = {**(facts(ctx, offer) if offer else {}), **extra}
    message = Message(
        id=uuid.uuid4(),
        operation_id=ctx.op.id,
        target_org_id=org_id,
        offer_id=offer.id if offer else None,
        reply_to_id=reply_to,
        template=template,
        body=TEMPLATES[template].format(**values),
        created_at=ctx.now,
    )
    message.status = transport.deliver(ctx.session, message)
    return message
