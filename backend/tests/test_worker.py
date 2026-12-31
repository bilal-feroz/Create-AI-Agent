"""AT09, AT11 and AT12: crashes, retries and duplicates in the background worker."""

from app.agent import orchestrator
from app.domain import operations
from app.domain.enums import ActorKind, LotState, OfferState, TaskType
from app.persistence.models import DomainEvent, Offer, OutboxTask, Shipment
from app.worker.runner import Worker


def test_a_task_from_a_crashed_worker_is_picked_up_once(demo):
    demo.act("coordinator", operations.activate)
    dead = Worker("dead")
    claim = dead.claim()
    assert claim.type == TaskType.REPLAN
    assert Worker("other").claim() is None
    demo.sql("update outbox_task set lease_until = now() - interval '1 second' where id = :id", id=claim.task_id)
    alive = Worker("alive")
    alive.run_until_idle()
    assert demo.count(Offer) == 3
    dead.execute(claim)  # The first worker wakes up late. It no longer owns the task.
    assert demo.count(Offer) == 3


def test_a_failing_task_rolls_back_retries_then_asks_for_help(demo, monkeypatch):
    demo.activate()
    demo.accept_all("P", work=False)

    def broken(ctx, task):
        orchestrator.commit_offer(ctx, task)
        raise RuntimeError("lost connection")

    monkeypatch.setitem(orchestrator.HANDLERS, TaskType.COMMIT_OFFER, (ActorKind.AGENT, broken))
    demo.work()
    task = demo.rows(OutboxTask, OutboxTask.type == "COMMIT_OFFER")[0]
    assert (task.state, task.attempts) == ("PENDING", 1)
    assert "lost connection" in task.last_error
    assert demo.count(Shipment) == 0 and demo.state_of("P") == LotState.HELD

    for _ in range(4):
        demo.sql("update outbox_task set not_before = null where operation_id = :op")
        demo.work()
    task = demo.rows(OutboxTask, OutboxTask.type == "COMMIT_OFFER")[0]
    assert (task.state, task.attempts) == ("FAILED", 5)
    assert len(demo.open_cases("TASK_FAILED")) == 1
    assert demo.count(Shipment) == 0


def test_running_a_finished_task_again_changes_nothing(demo):
    demo.run_to_booked()
    before = demo.count(DomainEvent)
    demo.sql("update outbox_task set state = 'PENDING' where operation_id = :op and type <> 'REPLAN'")
    demo.work()
    assert demo.count(Shipment) == 3
    assert demo.count(Offer, Offer.state == OfferState.COMMITTED) == 3
    extra = [e.type for e in demo.rows(DomainEvent) if e.seq > before]
    assert set(extra) <= {"PICKUP_PREPARED"}


def test_an_impossible_lot_is_escalated_with_the_measured_reason(demo):
    demo.activate()
    case = demo.open_cases("NO_FEASIBLE_ALTERNATIVE")[0]
    assert "lot C" in case.summary and "1500" in case.summary
    assert "DIMENSION_OUT_OF_TOLERANCE" in case.reasons


def test_timers_follow_the_operation_clock(demo):
    demo.activate()
    assert demo.work() == 0
    demo.clock("18:29")
    assert demo.offer("P").state == OfferState.PENDING_ACCEPTANCES
    demo.clock("18:30")
    kinds = {e.actor_kind for e in demo.rows(DomainEvent, DomainEvent.type == "OFFER_EXPIRED")}
    assert kinds == {ActorKind.TIMER}


def test_the_worker_reports_that_it_is_alive(demo):
    from app.persistence.db import unit_of_work
    from app.persistence.models import WorkerHeartbeat

    demo.worker.beat()
    with unit_of_work() as s:
        assert s.get(WorkerHeartbeat, "test-worker") is not None
