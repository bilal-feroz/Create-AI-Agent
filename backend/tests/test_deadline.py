"""The venue changes its closing time during the evening."""

import uuid
from datetime import timedelta
from urllib.parse import quote

import pytest

from app.domain import operations
from app.domain.enums import LotState, OfferState
from app.domain.errors import Conflict, Forbidden, Invalid
from app.domain.schedule import next_due
from app.fixtures.parts import at
from app.fixtures.scenarios import DATA
from app.fixtures.seed import seed_scenario
from app.persistence.db import unit_of_work
from app.persistence.models import DomainEvent, MaterialLot
from tests.test_api import Person, client  # noqa: F401
from tests.test_scenarios import PLACED, Evening


@pytest.fixture
def booked(demo):
    demo.run_to_booked()
    return demo


def move(demo, hhmm: str, who="coordinator"):
    demo.act(who, operations.move_deadline, at(hhmm))
    demo.work()


def test_trips_that_still_fit_stay_and_the_others_are_freed(booked):
    kept = {lot: booked.shipment(lot).id for lot in "PS"}
    move(booked, "20:00")
    assert {lot: booked.shipment(lot).id for lot in "PS"} == kept
    assert all(booked.state_of(lot) == LotState.RESERVED for lot in "PS")
    gone = booked.offer("T")
    assert gone.state == OfferState.CANCELLED_PRE_PICKUP
    assert gone.close_reason == "the venue now closes at 20:00"
    assert booked.state_of("T") == LotState.ELIGIBLE_AVAILABLE
    assert any("lot T" in c.summary for c in booked.open_cases("NO_FEASIBLE_ALTERNATIVE"))
    (event,) = booked.rows(DomainEvent, DomainEvent.type == "DEADLINE_MOVED")
    assert event.summary == "Closing time moved from 22:00 to 20:00. 2 of 3 trips still fit."
    assert event.data["dropped"] == [gone.code]


def test_it_does_not_use_up_a_try_for_the_lot(booked):
    (before,) = booked.rows(MaterialLot, MaterialLot.code == "T")
    move(booked, "20:00")
    (after,) = booked.rows(MaterialLot, MaterialLot.code == "T")
    assert after.offer_attempts == before.offer_attempts - 1


def test_the_venue_then_closes_at_the_new_time_and_not_at_the_old_one(booked):
    move(booked, "21:00")
    booked.clock("20:10")
    booked.clock("20:59")
    assert booked.operation().state == "ACTIVE"
    booked.clock("21:00")
    assert booked.operation().state == "CLEARANCE_CLOSED"


def test_more_time_keeps_everything_and_closes_later(booked):
    move(booked, "22:30")
    assert all(booked.state_of(lot) == LotState.RESERVED for lot in "PST")
    booked.clock("20:10")
    booked.clock("22:05")
    assert booked.operation().state == "ACTIVE"
    booked.clock("22:30")
    assert booked.operation().state == "CLEARANCE_CLOSED"


def test_a_missed_pickup_is_noticed_by_the_new_time(booked):
    """S could leave until late in the evening. With the earlier time, 19:45 is its last moment."""
    move(booked, "20:00")
    booked.clock("19:45")
    assert not [c for c in booked.open_cases("PICKUP_MISSED") if "Lot S" in c.summary]
    booked.clock("19:46")
    assert [c for c in booked.open_cases("PICKUP_MISSED") if "Lot S" in c.summary]


def test_the_next_moment_is_the_real_closing_time(booked):
    def coming():
        with unit_of_work() as s:
            op = booked.operation()
            return next_due(s, op, op.simulated_now)

    booked.sql("update shipment set state = 'CANCELLED_PRE_PICKUP' where operation_id = :op")
    assert coming().at == at("22:00")
    move(booked, "22:30")
    assert coming().at == at("22:30")


@pytest.mark.parametrize(
    ("when", "error"), [("22:00", "already"), ("18:25", "Nothing could leave"), ("17:00", "Nothing could leave")]
)
def test_times_that_make_no_sense_are_refused(booked, when, error):
    with pytest.raises(Invalid, match=error):
        move(booked, when)


def test_only_the_coordinator_and_only_while_it_runs(demo):
    with pytest.raises(Conflict, match="while the agent works"):
        move(demo, "21:00")
    demo.activate()
    for handle in ("supplier-a", "recipient-a", "dispatcher", "reviewer"):
        with pytest.raises(Forbidden):
            move(demo, "21:00", handle)


@pytest.mark.parametrize("key", list(DATA))
@pytest.mark.parametrize("earlier", [30, 105, 135])
def test_the_page_says_beforehand_what_will_happen(client, key, earlier):  # noqa: F811
    with unit_of_work() as s:
        demo = Evening(seed_scenario(s, uuid.uuid4(), key))
    demo.activate()
    demo.accept_all(*PLACED[key])
    target = DATA[key].DEADLINE - timedelta(minutes=earlier)
    boss = Person(client, demo.op_id, "coordinator")
    path = f"/operations/{demo.op_id}/deadline"
    said = boss.get(f"{path}?to={quote(target.isoformat())}")
    assert {t["lot"] for t in said} == set(PLACED[key])
    assert all(demo.state_of(lot) == LotState.RESERVED for lot in PLACED[key])
    boss.post(path, {"to": target.isoformat()})
    demo.work()
    for trip in said:
        state = LotState.RESERVED if trip["fits"] else LotState.HELD if trip["instead"] else None
        assert demo.state_of(trip["lot"]) == (state or LotState.ELIGIBLE_AVAILABLE)
