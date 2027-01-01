"""The stress test page: the same numbers every time, and nothing stored."""

import pytest
from fastapi.testclient import TestClient

from app.api import limits


@pytest.fixture
def client():
    from app.main import app

    limits.forget()
    return TestClient(app)


def test_the_same_question_has_the_same_answer(client):
    ask = "/demo/evenings?chance=20&part=1"
    first, again = client.get(ask).json(), client.get(ask).json()
    assert first["evenings"] == again["evenings"]
    assert (len(first["evenings"]), first["parts"], first["lots"], first["vehicles"]) == (10, 6, 10, 5)
    assert all(e["broken_rules"] == 0 for e in first["evenings"])
    assert all(e["plan_once_g"] <= e["agent_g"] <= e["foresight_g"] <= e["planned_g"] for e in first["evenings"])


def test_parts_are_different_evenings_and_more_trouble_moves_less(client):
    def moved(**ask):
        found = client.get("/demo/evenings", params=ask).json()["evenings"]
        return [e["plan_once_g"] for e in found]

    assert moved(part=0) != moved(part=1)
    assert sum(moved(chance=30)) < sum(moved(chance=10))


def test_only_a_few_sizes_can_be_asked_for(client):
    assert client.get("/demo/evenings?part=6").status_code == 422
    assert client.get("/demo/evenings?chance=15").status_code == 422
