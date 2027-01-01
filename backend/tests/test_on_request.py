"""The agent on a host without a worker: it works inside the requests, and nothing may get lost or happen twice."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.agent import orchestrator
from app.config import get_settings
from app.domain.enums import ActorKind, TaskType
from app.persistence.db import unit_of_work
from app.persistence.models import Offer, OutboxTask, Shipment
from app.worker.runner import Worker
from tests.test_api import Person


@pytest.fixture
def no_worker(monkeypatch):
    monkeypatch.setattr(get_settings(), "agent_runs", "requests")


@pytest.fixture
def boss(op_id) -> Person:
    from app.main import app

    return Person(TestClient(app, raise_server_exceptions=False), op_id, "coordinator")


def activate(person: Person) -> None:
    person.post(f"/operations/{person.op_id}/activate")


def activate_only(person: Person) -> None:
    """Stored, and answered as stored, although the agent could not run in this request."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(Worker, "run_until_idle", lambda *_: 1 / 0)
        activate(person)


def waiting(person: Person) -> int:
    return person.snapshot()["system"]["tasks_waiting"]


def test_the_agent_has_finished_when_a_write_is_answered(no_worker, demo, boss):
    activate(boss)
    assert demo.count(Offer) == 3
    system = boss.snapshot()["system"]
    assert (system["agent_runs"], system["worker_alive"], system["tasks_waiting"]) == ("requests", True, 0)


def test_with_a_worker_the_requests_leave_the_work_to_it(with_worker, demo, boss):
    activate(boss)
    assert waiting(boss) == 1
    assert demo.count(Offer) == 0


def test_the_next_look_goes_on_after_a_request_that_died(no_worker, demo, boss):
    activate_only(boss)
    dead = Worker("dead").claim()
    assert dead.type == TaskType.REPLAN
    assert waiting(boss) == 1 and demo.count(Offer) == 0
    demo.sql("update outbox_task set lease_until = now() - interval '1 second' where id = :id", id=dead.task_id)
    assert waiting(boss) == 0
    assert demo.count(Offer) == 3


def test_a_failed_step_is_tried_again_while_the_page_is_open(no_worker, demo, boss):
    activate(boss)
    demo.accept_all("P", work=False)

    def broken(ctx, task):
        raise RuntimeError("lost connection")

    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(orchestrator.HANDLERS, TaskType.COMMIT_OFFER, (ActorKind.AGENT, broken))
        assert waiting(boss) == 1
    assert waiting(boss) == 1, "it waits a moment before it tries again"
    assert demo.rows(OutboxTask, OutboxTask.type == "COMMIT_OFFER")[0].attempts == 1
    demo.sql("update outbox_task set not_before = null where operation_id = :op")
    assert waiting(boss) == 0
    assert demo.count(Shipment) == 1


def test_many_open_pages_do_the_work_once(no_worker, demo, boss):
    activate_only(boss)
    with ThreadPoolExecutor(8) as pool:
        assert len(list(pool.map(lambda _: boss.snapshot(), range(16)))) == 16
    assert demo.count(Offer) == 3
    assert [t.attempts for t in demo.rows(OutboxTask, OutboxTask.type == "REPLAN")] == [1]


def test_a_request_only_works_on_its_own_operation(no_worker, demo, boss):
    other = boss.client.post("/demo/operations").json()["operation_id"]
    activate_only(Person(boss.client, other, "coordinator"))
    activate(boss)
    assert demo.count(Offer) == 3
    with unit_of_work() as s:
        states = s.scalars(select(OutboxTask.state).where(OutboxTask.operation_id == other)).all()
    assert set(states) == {"PENDING"}


def test_a_page_that_is_up_to_date_gets_an_empty_answer(with_worker, demo, boss):
    path = f"/operations/{boss.op_id}/snapshot"
    tag = boss.snapshot()["tag"]
    same = boss.client.get(f"{path}?have={tag}", headers=boss.headers)
    assert (same.status_code, same.content) == (204, b"")
    assert boss.get(f"{path}?have=old")["tag"] == tag
    activate(boss)
    started = boss.get(f"{path}?have={tag}")["tag"]
    assert started != tag
    demo.work()
    assert len(boss.get(f"{path}?have={started}")["offers"]) == 3
