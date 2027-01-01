"""What keeps a public demo from being emptied, filled up or run up a bill."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.agent.extraction import Draft
from app.api import limits
from app.api.routes import intake as intake_route
from app.config import Settings, get_settings
from app.domain.errors import TooMany
from app.fixtures import seed
from app.persistence.db import unit_of_work
from app.persistence.models import Operation
from app.worker.runner import Worker


@pytest.fixture(autouse=True)
def fresh():
    limits.forget()
    yield
    limits.forget()


@pytest.fixture
def client(database):
    from app.main import app

    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def no_copies(database):
    with unit_of_work() as s:
        for operation_id in s.scalars(seed._copies()).all():
            seed.clear(s, operation_id)


def copy_aged(hours: float, *, touched: float | None = None) -> uuid.UUID:
    """A demo copy opened this long ago and last used at the second age."""
    with unit_of_work() as s:
        made = seed.seed_canonical(s, uuid.uuid4())
        s.get(Operation, made).created_at = datetime.now(UTC) - timedelta(hours=hours)
        s.execute(seed.text("set local aftershow.demo_reset = 'on'"))
        used = datetime.now(UTC) - timedelta(hours=hours if touched is None else touched)
        s.execute(seed.text("set local session_replication_role = replica"))
        s.execute(
            seed.text("update domain_event set recorded_at = :at where operation_id = :op"),
            {"at": used, "op": made},
        )
        return made


def exists(operation_id: uuid.UUID) -> bool:
    with unit_of_work() as s:
        return s.get(Operation, operation_id) is not None


def test_one_visitor_cannot_open_demos_without_end(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "demos_per_visitor", 2)
    mine, theirs = {"x-forwarded-for": "203.0.113.7, 10.0.0.1"}, {"x-forwarded-for": "203.0.113.8"}
    assert [client.post("/demo/operations", headers=mine).status_code for _ in range(3)] == [201, 201, 429]
    refused = client.post("/demo/operations", headers=mine).json()
    assert refused["code"] == "TOO_MANY_REQUESTS" and 0 < refused["details"]["retry_after_seconds"] <= 3600
    assert client.post("/demo/operations", headers=theirs).status_code == 201


def test_a_demo_in_use_is_never_deleted_to_make_room(no_copies, monkeypatch):
    monkeypatch.setattr(seed, "MAX_COPIES", 2)
    busy, idle = copy_aged(5, touched=0.1), copy_aged(3, touched=2)
    with unit_of_work() as s:
        newest = seed.new_copy(s)
    assert exists(busy) and exists(newest) and not exists(idle)
    with pytest.raises(TooMany), unit_of_work() as s:
        seed.new_copy(s)
    assert exists(busy) and exists(newest)


def test_the_worker_deletes_copies_after_a_day(no_copies):
    old, recent = copy_aged(25, touched=0.1), copy_aged(23)
    worker = Worker("tidy")
    worker.tidy()
    assert not exists(old) and exists(recent)
    late = copy_aged(25)
    worker.tidy()  # Only every ten minutes.
    assert exists(late)


@pytest.fixture
def paid(monkeypatch):
    """Counts readings that would cost money."""
    seen = []

    def read_text(kind, text, day):
        seen.append(text)
        return Draft(parser="live:test")

    monkeypatch.setattr(intake_route, "read_text", read_text)
    monkeypatch.setattr(get_settings(), "llm_mode", "live")
    return seen


def signed_in(client, op_id, handle="supplier-a"):
    login = client.post("/auth/demo-login", json={"operation_id": str(op_id), "handle": handle}).json()
    return {"authorization": f"Bearer {login['token']}"}


def test_a_repeated_message_is_paid_for_once(client, op_id, paid):
    headers = {**signed_in(client, op_id), "idempotency-key": "same-message-1"}
    body = {"title": "Panels", "text": "8 plywood panels"}
    first = client.post(f"/operations/{op_id}/lots", json=body, headers=headers)
    again = client.post(f"/operations/{op_id}/lots", json=body, headers=headers)
    assert (first.status_code, again.status_code) == (201, 201)
    assert again.json() == {**first.json(), "repeated": True}
    assert len(paid) == 1


def test_one_visitor_cannot_use_up_the_model(client, op_id, paid, monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_readings_per_visitor", 1)
    headers = signed_in(client, op_id)
    body = {"title": "Panels", "text": "8 plywood panels"}
    answers = [client.post(f"/operations/{op_id}/lots", json=body, headers=headers).status_code for _ in range(2)]
    assert answers == [201, 429] and len(paid) == 1
    by_hand = client.post(f"/operations/{op_id}/lots", json={"title": "Panels"}, headers=headers)
    assert by_hand.status_code == 201


def test_a_message_from_the_wrong_role_is_never_paid_for(client, op_id, paid):
    body = {"title": "Panels", "text": "8 plywood panels"}
    headers = signed_in(client, op_id, "recipient-a")
    assert client.post(f"/operations/{op_id}/lots", json=body, headers=headers).status_code == 403
    assert paid == []


def test_the_example_secret_only_works_on_this_machine():
    assert Settings(_env_file=None, allowed_origins="http://localhost:3000,http://127.0.0.1:3000")
    with pytest.raises(ValidationError, match="SESSION_SECRET"):
        Settings(_env_file=None, allowed_origins="https://demo.example.com")
    assert Settings(_env_file=None, allowed_origins="https://demo.example.com", session_secret="x" * 40)
