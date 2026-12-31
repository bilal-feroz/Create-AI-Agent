from types import SimpleNamespace

import pytest

from app.domain.enums import HoldState, LotState, OfferState, ShipmentState
from app.domain.errors import Conflict
from app.domain.transitions import TABLES, allowed, move


def test_move_changes_state():
    lot = SimpleNamespace(state="ELIGIBLE_AVAILABLE")
    move(lot, LotState.HELD)
    assert lot.state == LotState.HELD


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (ShipmentState.IN_CUSTODY, ShipmentState.CANCELLED_PRE_PICKUP),
        (ShipmentState.RECEIPT_VERIFIED, ShipmentState.CANCELLED_PRE_PICKUP),
        (LotState.PICKED_UP, LotState.ELIGIBLE_AVAILABLE),
        (LotState.EXCLUDED, LotState.ELIGIBLE_AVAILABLE),
        (OfferState.EXPIRED, OfferState.COMMITTED),
        (HoldState.COMMITTED_ACTIVE, HoldState.EXPIRED),
    ],
)
def test_unsafe_moves_are_refused(current, target):
    with pytest.raises(Conflict):
        move(SimpleNamespace(state=current), target)


def test_verified_reuse_is_only_reachable_through_delivery():
    sources = {s for s, targets in TABLES[LotState].items() if LotState.REUSE_INTENT_VERIFIED in targets}
    assert sources == {LotState.DELIVERED_RECEIPT_PENDING}
    assert not allowed(LotState.RESERVED, LotState.REUSE_INTENT_VERIFIED)
