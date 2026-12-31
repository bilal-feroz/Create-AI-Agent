"""AT05, AT09 and AT19 on a real database with real parallel connections."""

import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.domain import offers
from app.domain.errors import DomainError
from app.fixtures import seed
from app.persistence.db import unit_of_work
from app.persistence.models import Acceptance, DomainEvent, Hold, Offer, OutboxTask, PlanRun, Shipment
from app.worker.runner import Worker


def together(*jobs):
    """Run jobs at the same time and return their results or errors."""

    def safe(job):
        try:
            return job()
        except DomainError as err:
            return err

    with ThreadPoolExecutor(len(jobs)) as pool:
        return list(pool.map(safe, jobs))


def test_parallel_workers_make_one_plan_and_one_booking_each(demo):
    from app.domain import operations

    demo.act("coordinator", operations.activate)
    workers = [Worker(f"w{i}") for i in range(4)]
    together(*(w.run_until_idle for w in workers))
    assert demo.count(Offer) == 3
    offer = demo.offer("P")
    together(*(lambda h=h: demo.decide(h, offer) for h in demo.parties(offer) for _ in range(3)))
    demo.accept_all("S", "T", work=False)
    together(*(w.run_until_idle for w in workers))
    assert demo.count(Shipment) == 3
    with unit_of_work() as s:
        assert s.scalar(select(func.count()).select_from(Acceptance)) == 9
    assert demo.count(OutboxTask, OutboxTask.state == "FAILED") == 0


def test_parallel_cancellations_release_once(demo):
    demo.run_to_booked()
    offer = demo.offer("P")

    def cancel(handle):
        return demo.act(handle, lambda ctx: offers.cancel(ctx, ctx.session.get(Offer, offer.id), "off"))

    together(*(lambda h=h: cancel(h) for h in ("recipient-a", "recipient-a", "supplier-a", "dispatcher")))
    assert demo.event_types().count("OFFER_CANCELLED") == 1
    assert demo.demand("A").reserved_quantity == 0
    assert demo.count(Hold, Hold.offer_id == offer.id, Hold.state == "RELEASED_PRE_PICKUP") == 1


def _copy_hold(session, source: Hold, offer_id, **changes) -> Hold:
    columns = {c.key: getattr(source, c.key) for c in Hold.__table__.columns}
    return Hold(**{**columns, "id": uuid.uuid4(), "offer_id": offer_id, **changes})


@pytest.mark.parametrize("clash", ["lot", "slot", "vehicle"])
def test_the_database_itself_refuses_double_allocation(demo, clash):
    """Skips the application on purpose. The constraints have to hold alone."""
    demo.activate()
    p, s_offer = demo.offer("P"), demo.offer("S")
    with unit_of_work() as s:
        hold = s.scalars(select(Hold).where(Hold.offer_id == p.id)).one()
        other = s.scalars(select(Hold).where(Hold.offer_id == s_offer.id)).one()
        s.expunge_all()
    demo.sql("update hold set state = 'EXPIRED' where id = :id", id=other.id)
    changes = {"lot_id": other.lot_id, "slot_id": other.slot_id, "vehicle_no": other.vehicle_no}
    del changes[{"lot": "lot_id", "slot": "slot_id", "vehicle": "vehicle_no"}[clash]]
    demo.sql("delete from hold where id = :id", id=other.id)
    with pytest.raises(IntegrityError), unit_of_work() as s:
        s.add(_copy_hold(s, hold, s_offer.id, **changes))


def test_demand_counters_cannot_exceed_the_need(demo):
    with pytest.raises(IntegrityError):
        demo.sql("update demand set reserved_quantity = 9 where operation_id = :op and code = 'A'")


@pytest.mark.parametrize("table", ["domain_event", "acceptance"])
def test_history_cannot_be_rewritten(demo, table):
    demo.run_to_booked()
    with pytest.raises(DBAPIError, match="append-only"):
        demo.sql(f"delete from {table}")
    column = "summary" if table == "domain_event" else "decision"
    with pytest.raises(DBAPIError, match="append-only"):
        demo.sql(f"update {table} set {column} = 'x'")


def test_budget_holds_when_offers_compete(demo):
    from app.domain import operations

    demo.act("coordinator", operations.change_policy, {"operation_budget_fils": 32_000})
    demo.activate()
    with unit_of_work() as s:
        held = s.scalar(
            select(func.sum(Hold.cost_fils)).where(Hold.operation_id == demo.op_id, Hold.state == "SOFT_ACTIVE")
        )
    assert 0 < held <= 32_000
    # The heaviest combination that fits: P (96 kg) and one of the 30 kg lots.
    assert demo.rows(PlanRun)[-1].objective["mass_g"] == 126_000


def test_event_numbers_stay_unique_under_load(demo):
    demo.activate()
    jobs = [lambda h=h, x=x: demo.decide(h, demo.offer(x)) for x in "PST" for h in demo.parties(demo.offer(x))]
    together(*jobs, demo.worker.run_until_idle)
    demo.work()
    seqs = sorted(e.seq for e in demo.rows(DomainEvent))
    assert seqs == list(range(1, len(seqs) + 1))


def test_first_visitors_can_all_open_a_demo_at_once(demo):
    """The people in the demo are shared, so the first copies on an empty database race to create them."""
    demo.sql("truncate operation, app_user, organization cascade")
    with ThreadPoolExecutor(6) as pool:
        copies = list(pool.map(lambda _: _new_copy(), range(6)))
    assert len(set(copies)) == 6


def _new_copy():
    with unit_of_work() as s:
        return seed.new_copy(s)
