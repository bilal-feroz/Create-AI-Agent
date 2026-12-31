"""Permitted state changes. Anything not listed here is refused."""

from enum import StrEnum

from app.domain.enums import HoldState as H
from app.domain.enums import LotState as L
from app.domain.enums import OfferState as O
from app.domain.enums import OperationState as Op
from app.domain.enums import ShipmentState as S
from app.domain.errors import Conflict

LOT = {
    L.DRAFT: {L.REVIEW_REQUIRED, L.ELIGIBLE_AVAILABLE, L.EXCLUDED, L.WITHDRAWN},
    L.REVIEW_REQUIRED: {L.ELIGIBLE_AVAILABLE, L.EXCLUDED, L.WITHDRAWN},
    L.ELIGIBLE_AVAILABLE: {L.HELD, L.UNPLACED_AT_CLOSE, L.WITHDRAWN, L.REVIEW_REQUIRED, L.EXCLUDED},
    L.HELD: {L.RESERVED, L.ELIGIBLE_AVAILABLE},
    L.RESERVED: {L.PICKED_UP, L.ELIGIBLE_AVAILABLE},
    L.PICKED_UP: {L.DELIVERED_RECEIPT_PENDING, L.EXCEPTION},
    L.DELIVERED_RECEIPT_PENDING: {L.REUSE_INTENT_VERIFIED, L.EXCEPTION},
    L.REUSE_INTENT_VERIFIED: {L.REUSE_INSTALLED_VERIFIED},
}

OFFER = {
    O.PENDING_ACCEPTANCES: {O.ACCEPTED_ALL, O.EXPIRED, O.DECLINED, O.SUPERSEDED},
    O.ACCEPTED_ALL: {O.COMMITTED, O.EXPIRED, O.DECLINED, O.SUPERSEDED},
    O.COMMITTED: {O.CANCELLED_PRE_PICKUP, O.COMPLETED, O.EXCEPTION},
}

HOLD = {
    H.SOFT_ACTIVE: {H.COMMITTED_ACTIVE, H.RELEASED_PRE_PICKUP, H.EXPIRED},
    H.COMMITTED_ACTIVE: {H.RELEASED_ON_COMPLETION, H.RELEASED_PRE_PICKUP},
}

SHIPMENT = {
    S.READY_FOR_PICKUP: {S.IN_CUSTODY, S.CANCELLED_PRE_PICKUP},
    S.IN_CUSTODY: {S.DELIVERED_PENDING_RECEIPT, S.EXCEPTION},
    S.DELIVERED_PENDING_RECEIPT: {S.RECEIPT_VERIFIED, S.EXCEPTION},
}

OPERATION = {
    Op.DRAFT: {Op.ACTIVE},
    Op.ACTIVE: {Op.PAUSED, Op.CLEARANCE_CLOSED},
    Op.PAUSED: {Op.ACTIVE, Op.CLEARANCE_CLOSED},
    Op.CLEARANCE_CLOSED: {Op.RECONCILED},
}

TABLES = {L: LOT, O: OFFER, H: HOLD, S: SHIPMENT, Op: OPERATION}


def allowed(current: StrEnum, target: StrEnum) -> bool:
    return target in TABLES[type(target)].get(current, set())


def move(entity, target: StrEnum) -> None:
    """Change entity.state, or refuse if the transition is not permitted."""
    kind = type(target)
    current = kind(entity.state)
    if not allowed(current, target):
        raise Conflict(
            "INVALID_TRANSITION",
            f"{entity.__class__.__name__} cannot move from {current} to {target}",
            current=current,
            target=target,
        )
    entity.state = target
