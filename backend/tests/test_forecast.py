"""The way out that the page shows before a trip breaks is the trip the agent really offers after it breaks."""

import uuid

import pytest

from app.api.access import read
from app.api.schemas import BackupView
from app.api.tokens import Who
from app.api.views import SnapshotBuilder
from app.domain.enums import OfferState
from app.fixtures.seed import seed_scenario
from app.persistence.db import unit_of_work
from app.planner.backup import Failure
from tests.test_scenarios import PLACED, Evening

CASES = [(key, lot, failure) for key, lots in PLACED.items() for lot in lots for failure in Failure]


def forecast(demo: Evening, handle: str) -> list[BackupView]:
    with read(Who(demo.actor(handle).user_id, demo.op_id), demo.op_id) as view:
        return SnapshotBuilder(view).build().backups


@pytest.fixture
def evening(database, request):
    with unit_of_work() as s:
        demo = Evening(seed_scenario(s, uuid.uuid4(), request.param))
    demo.activate()
    demo.accept_all(*PLACED[request.param])
    return demo


@pytest.mark.parametrize(
    ("evening", "lot", "failure"), CASES, indirect=["evening"], ids=[f"{k}-{x}-{f}" for k, x, f in CASES]
)
def test_the_agent_does_what_it_said_it_would(evening, lot, failure):
    offer = evening.offer(lot)
    said = next(b for b in forecast(evening, "coordinator") if (b.offer_id, b.failure) == (offer.id, failure))
    _, recipient, driver = evening.parties(offer)
    evening.cancel(recipient if failure == Failure.BUYER else driver, lot)
    now = evening.offer(lot)
    if said.found:
        assert now.id != offer.id and now.state == OfferState.PENDING_ACCEPTANCES
        did = (now.terms["need"], now.terms["vehicle"], now.pickup_start, now.landed_cost_fils, now.needs_review)
        assert did == (said.need, said.vehicle, said.pickup_start, said.landed_cost_fils, said.needs_review)
        assert said.cost_change_fils == now.landed_cost_fils - offer.landed_cost_fils
    else:
        assert said.obstacle
        assert now.id == offer.id and now.state == OfferState.CANCELLED_PRE_PICKUP
        assert any(f"lot {lot}" in c.summary for c in evening.open_cases("NO_FEASIBLE_ALTERNATIVE"))


@pytest.mark.parametrize("evening", ["hall"], indirect=True)
def test_only_the_people_who_run_the_evening_see_it(evening):
    assert len(forecast(evening, "coordinator")) == len(forecast(evening, "reviewer")) == 6
    for handle in ("supplier-a", "recipient-a", "dispatcher"):
        assert forecast(evening, handle) == []
