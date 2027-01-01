"""Every demo scenario, from the first plan to the last receipt, with the trouble it was written for."""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.api.access import read
from app.api.tokens import Who
from app.api.views import SnapshotBuilder
from app.domain.enums import LotState
from app.fixtures.parts import at
from app.fixtures.scenarios import DATA, SCENARIOS
from app.fixtures.seed import seed_scenario
from app.persistence.db import unit_of_work
from app.persistence.models import CarrierSlot, Demand, MaterialLot, Membership, Offer, User
from tests.driver import Driver

TROUBLE = {s.key: s.trouble for s in SCENARIOS}
# The first and second trip of the lot in trouble: need, slot, cost in AED, and whether a person approves it.
TRIPS = {
    "hall": (("A", "V1-A", 190, False), ("B", "V1-B", 215, False)),
    "stage": (("C", "V2-C", 220, False), ("C", "V5-C", 240, False)),
    "ballroom": (("A", "V1-A", 240, False), ("A", "V1-A2", 240, False)),
    "majlis": (("A", "V1-A", 235, False), ("B", "V5-B", 300, True)),
}
LEFT = {
    "hall": {"C": LotState.UNPLACED_AT_CLOSE, "X": LotState.EXCLUDED},
    "stage": {"X": LotState.EXCLUDED},
    "ballroom": {"X": LotState.EXCLUDED},
    # Nobody has confirmed that the gas is out of the fire bowls, so the agent never touches them.
    "majlis": {"X": LotState.REVIEW_REQUIRED},
}
# The only other trip is a little too dear, so the agent asks one person to meet it.
ASKED = {"ballroom": ("banquet-rental", "AED 120", "AED 110")}
PLACED = {"hall": "PST", "stage": "BGLW", "ballroom": "HKRW", "majlis": "KMRW"}


class Evening(Driver):
    """Finds the three sides of an offer by who owns the lot, the need and the vehicle."""

    def parties(self, offer: Offer) -> tuple[str, str, str]:
        with unit_of_work() as s:
            orgs = (
                s.get(MaterialLot, offer.lot_id).supplier_org_id,
                s.get(Demand, offer.demand_id).recipient_org_id,
                s.get(CarrierSlot, offer.slot_id).carrier_org_id,
            )
            people = select(User.organization_id, User.handle).join(Membership, Membership.user_id == User.id)
            rows = s.execute(people.where(Membership.operation_id == self.op_id).order_by(User.handle.desc()))
            by_org = {org: handle for org, handle in rows if handle != "dispatcher"}
            return tuple(by_org[org] for org in orgs)

    def trip(self, lot: str) -> tuple:
        offer = self.offer(lot)
        return offer.terms["need"], offer.terms["slot"], offer.landed_cost_fils / 100, offer.needs_review


@pytest.fixture
def evening(database, request):
    with unit_of_work() as s:
        return request.param, Evening(seed_scenario(s, uuid.uuid4(), request.param))


@pytest.mark.parametrize("evening", list(DATA), indirect=True, ids=list(DATA))
def test_scenario_plays_from_plan_to_receipt(evening):
    play(*evening)


def play(key: str, demo: Evening):
    trouble, (first, second) = TROUBLE[key], TRIPS[key]
    start = DATA[key].START

    demo.activate()
    offered = {o.terms["lot"] for o in demo.rows(Offer)}
    assert offered == set(PLACED[key])
    assert demo.trip(trouble.lot) == first
    demo.accept_all(*PLACED[key])
    assert all(demo.state_of(lot) == LotState.RESERVED for lot in PLACED[key])

    demo.clock(start + timedelta(minutes=10))
    suggestion = demo.write(trouble.handle, trouble.lot, trouble.message)
    assert (suggestion.works is False) == (key in ASKED)
    demo.confirm(trouble.handle, suggestion)
    if key in ASKED:
        handle, before, after = ASKED[key]
        (ask,) = demo.asks("OPEN")
        assert [(c["before"], c["after"]) for c in ask.changes] == [(before, after)]
        demo.answer(handle, ask, True)
    assert demo.trip(trouble.lot) == second

    demo.accept_all(trouble.lot)
    if second[3]:
        assert demo.state_of(trouble.lot) == LotState.HELD
        demo.decide("reviewer", demo.offer(trouble.lot))
        demo.work()
    assert all(demo.state_of(lot) == LotState.RESERVED for lot in PLACED[key])

    moments = []
    for lot in PLACED[key]:
        offer = demo.offer(lot)
        assert offer.pickup_end <= DATA[key].DEADLINE - timedelta(minutes=15)
        moments += [(offer.pickup_end, lot, "pickup"), (offer.delivery_end, lot, "delivery")]
    for when, lot, step in sorted(moments):
        if when > demo.operation().simulated_now:
            demo.clock(when)
        supplier, recipient, driver = demo.parties(demo.offer(lot))
        if step == "pickup":
            demo.pickup(supplier, lot)
            demo.pickup(driver, lot)
        else:
            demo.deliver(driver, lot)
            reference = demo.offer(lot).terms["procurement_reference"]
            demo.deliver(
                recipient, lot, condition="GOOD", procurement_reference=reference, intended_use="Next event"
            )
    assert all(demo.state_of(lot) == LotState.REUSE_INTENT_VERIFIED for lot in PLACED[key])

    if demo.operation().simulated_now < DATA[key].DEADLINE:
        demo.clock(DATA[key].DEADLINE)
    assert demo.operation().state == "CLEARANCE_CLOSED"
    left = {row["code"]: demo.state_of(row["code"]) for row in DATA[key].LOTS if row["code"] not in PLACED[key]}
    assert left == LEFT[key]


@pytest.mark.parametrize("key", list(DATA))
def test_every_trouble_names_a_person_and_lot_of_its_scenario(key):
    people = {handle: role for handle, _, _, role in DATA[key].PEOPLE}
    assert people[TROUBLE[key].handle] in ("supplier", "recipient", "carrier")
    assert TROUBLE[key].lot in PLACED[key]
    assert DATA[key].START < DATA[key].DEADLINE <= at("23:59")


class Watched(Evening):
    """Looks at the page before and after every step. One tag must never stand for two different pages."""

    def __init__(self, op_id):
        super().__init__(op_id)
        self.pages: dict[tuple, str] = {}

    def look(self, handle: str):
        who = Who(self.actor(handle).user_id, self.op_id)
        with read(who, self.op_id) as view:
            page = SnapshotBuilder(view).build()
        page.system.worker_seen_seconds_ago = None
        body = page.model_dump_json()
        assert self.pages.setdefault((handle, page.tag), body) == body

    def act(self, handle: str, *args, **kwargs):
        self.look(handle)
        try:
            return super().act(handle, *args, **kwargs)
        finally:
            self.look(handle)
            self.look("coordinator")

    def work(self) -> int:
        count = 0
        while self.worker.run_one():
            self.look("coordinator")
            count += 1
        return count


@pytest.mark.parametrize("evening", ["hall", "majlis"], indirect=True)
def test_one_tag_never_stands_for_two_pages(evening):
    key, demo = evening
    watched = Watched(demo.op_id)
    play(key, watched)
    assert len(watched.pages) > 30
