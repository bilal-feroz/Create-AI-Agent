"""When nothing fits, the agent asks one person for one small change. They decide."""

from dataclasses import replace
from datetime import timedelta

import pytest

from app.agent.snapshot import build_snapshot
from app.domain import intake
from app.domain.enums import Decision, Role
from app.domain.errors import Conflict, NotFound
from app.fixtures import ballroom, canonical
from app.fixtures.canonical import at
from app.fixtures.scenarios import DATA
from app.fixtures.snapshots import full_hall, venue_snapshot
from app.persistence.models import CarrierSlot, MaterialLot, Offer
from app.planner import backup, gap
from app.planner.candidates import feasible_edges, generate
from app.planner.solver import solve_exact
from app.planner.validate import violations
from tests.driver import Driver


def raise_price_until_a_refuses(demo: Driver, price: int) -> None:
    """The supplier wants more, recipient A walks away, and B can pay AED 230 at most."""
    demo.activate()
    demo.confirm("supplier-a", demo.write("supplier-a", "P", f"We need AED {price} for the panels"))
    demo.decide("recipient-a", demo.offer("P"), Decision.DECLINE, reason="too expensive now")
    demo.work()


def values(ask) -> tuple[str, str, str]:
    (change,) = ask.changes
    return change["field"], change["before"], change["after"]


def test_five_dirhams_do_not_strand_the_lot(demo):
    raise_price_until_a_refuses(demo, 100)
    (ask,) = demo.asks("OPEN")
    assert (ask.role, values(ask), ask.mass_g) == (
        "supplier",
        ("asking_price_fils", "AED 100", "AED 95"),
        96_000,
    )
    assert ask.obstacle == "Landed cost AED 235 is over AED 230"
    # Nobody has to step in while the question may still help.
    assert not [c for c in demo.open_cases("NO_FEASIBLE_ALTERNATIVE") if c.lot_id == ask.lot_id]
    demo.answer("supplier-a", ask, True)
    offer = demo.offer("P")
    assert (offer.terms["need"], offer.landed_cost_fils, offer.state) == ("B", 23_000, "PENDING_ACCEPTANCES")
    # A yes is not a booking. All three still sign the whole offer, the supplier too.
    demo.accept_all("P")
    assert demo.state_of("P") == "RESERVED"


def test_the_question_does_not_give_away_what_the_buyer_can_pay(demo):
    raise_price_until_a_refuses(demo, 100)
    (ask,) = demo.asks()
    assert "AED 95 instead of AED 100" in ask.question and "pickup 19:00 to 19:20" in ask.question
    assert "230" not in ask.question and "Workshop" not in ask.question


def test_a_no_is_final_and_the_next_person_is_asked(demo):
    raise_price_until_a_refuses(demo, 100)
    asked = []
    for handle in ("supplier-a", "dispatcher", "recipient-b"):
        (ask,) = demo.asks("OPEN")
        asked.append((ask.role, *values(ask)))
        demo.answer(handle, ask, False)
    assert asked == [
        ("supplier", "asking_price_fils", "AED 100", "AED 95"),
        ("carrier", "quote_fils", "AED 135", "AED 130"),
        ("recipient", "max_landed_cost_fils", "AED 230", "AED 235"),
    ]
    assert demo.asks("OPEN") == []
    (case,) = [c for c in demo.open_cases("NO_FEASIBLE_ALTERNATIVE") if "lot P" in c.summary]
    assert "AED 235 is over AED 230" in case.summary
    # Planning again does not start it all over.
    demo.act("coordinator", lambda ctx: ctx.request_replan("once more"))
    demo.work()
    assert len(demo.asks()) == 3 and demo.asks("OPEN") == []


@pytest.mark.parametrize(
    ("handle", "column"), [("dispatcher", "quote_fils"), ("recipient-b", "max_landed_cost_fils")]
)
def test_a_yes_from_any_side_changes_only_that_side(demo, handle, column):
    raise_price_until_a_refuses(demo, 100)
    while demo.asks("OPEN")[0].changes[0]["field"] != column:
        (ask,) = demo.asks("OPEN")
        demo.answer({"supplier": "supplier-a", "carrier": "dispatcher"}[ask.role], ask, False)
    demo.answer(handle, demo.asks("OPEN")[0], True)
    offer = demo.offer("P")
    lot, slot = (
        demo.rows(MaterialLot, MaterialLot.code == "P")[0],
        demo.rows(CarrierSlot, CarrierSlot.code == "V1-B")[0],
    )
    need = demo.demand("B")
    expected = {"dispatcher": (10_000, 13_000, 23_000), "recipient-b": (10_000, 13_500, 23_500)}[handle]
    assert (lot.asking_price_fils, slot.quote_fils, need.max_landed_cost_fils) == expected
    assert offer.terms["need"] == "B" and offer.landed_cost_fils == offer.lot_price_fils + offer.carrier_quote_fils


def test_too_much_is_not_even_asked(demo):
    demo.activate()
    demo.confirm("supplier-a", demo.write("supplier-a", "P", "We need AED 150 for the panels"))
    assert demo.asks() == []
    assert [c for c in demo.open_cases("NO_FEASIBLE_ALTERNATIVE") if "lot P" in c.summary]


def test_no_answer_counts_as_no(demo):
    raise_price_until_a_refuses(demo, 100)
    (ask,) = demo.asks("OPEN")
    demo.clock(ask.expires_at)
    assert demo.asks()[0].state == "LAPSED"
    with pytest.raises(Conflict, match="closed"):
        demo.answer("supplier-a", ask, True)
    # Someone else may still help, but the supplier is left alone.
    assert [a.role for a in demo.asks("OPEN")] == ["carrier"]


def test_only_the_person_who_was_asked_can_answer(demo):
    raise_price_until_a_refuses(demo, 100)
    (ask,) = demo.asks("OPEN")
    for handle in ("supplier-b", "recipient-b", "dispatcher", "coordinator", "reviewer"):
        with pytest.raises(NotFound):
            demo.answer(handle, ask, True)
    demo.answer("supplier-a", ask, True)
    demo.answer("supplier-a", ask, True)
    with pytest.raises(Conflict):
        demo.answer("supplier-a", ask, False)
    assert len(demo.rows(Offer, Offer.state == "PENDING_ACCEPTANCES")) == 3


def test_a_question_is_taken_back_when_it_is_no_longer_needed(demo):
    raise_price_until_a_refuses(demo, 100)
    (ask,) = demo.asks("OPEN")
    demo.act("dispatcher", lambda ctx: _cheaper(ctx))
    demo.work()
    assert demo.asks()[0].state == "WITHDRAWN"
    assert demo.offer("P").terms["need"] == "B"
    with pytest.raises(Conflict, match="closed"):
        demo.answer("supplier-a", ask, True)


def _cheaper(ctx):
    slot = next(s for s in ctx.session.query(CarrierSlot).filter_by(operation_id=ctx.op.id) if s.code == "V1-B")
    intake.change_slot(ctx, slot, {"quote_fils": 12_000})
    ctx.request_replan("a cheaper vehicle")


def test_closing_the_venue_ends_every_question(demo):
    raise_price_until_a_refuses(demo, 100)
    demo.sql("update outbox_task set state = 'DONE' where operation_id = :op and type = 'EXPIRE_ASK'")
    while demo.operation().simulated_now < canonical.DEADLINE:
        demo.clock(min(demo.operation().simulated_now + timedelta(hours=1), canonical.DEADLINE))
    assert demo.asks("OPEN") == []


def test_half_an_hour_is_asked_of_a_buyer_and_more_is_not():
    """The ballroom, where the buyer of the tables can suddenly only receive later."""
    start = venue_snapshot(ballroom)
    start = replace(start, slots=tuple(s for s in start.slots if s.code == "V1-A"))

    def with_start(hhmm: str):
        late = tuple(replace(d, receive_from=at(hhmm)) if d.code == "A" else d for d in start.demands)
        return gap_for(replace(start, demands=late), "lot-R")

    assert with_start("16:30") is None  # It still fits: the trip arrives at 16:30.
    found = with_start("17:00")
    assert (found.role, found.field, found.value, found.size) == (Role.RECIPIENT, "receive_from", at("16:30"), 1)
    assert with_start("17:01") is None


def gap_for(snapshot, lot_id: str):
    candidates = generate(snapshot)
    plan = solve_exact(snapshot, feasible_edges(candidates))
    return gap.find(snapshot, candidates, plan).get(lot_id)


@pytest.mark.parametrize("key", list(DATA))
def test_no_venue_starts_with_a_question(key):
    start = venue_snapshot(DATA[key])
    candidates = generate(start)
    assert gap.find(start, candidates, solve_exact(start, feasible_edges(candidates))) == {}


def test_questions_in_a_full_hall_stay_small_and_really_help():
    asked = 0
    for seed in range(12):
        hall = full_hall(seed, lots=7, buyers=7, vans=3)
        candidates = generate(hall)
        plan = solve_exact(hall, feasible_edges(candidates))
        questions = gap.find(hall, candidates, plan)
        everyone = hall
        for found in questions.values():
            asked += 1
            assert 0 < found.size <= 1
            assert found.answer_by >= hall.now + timedelta(minutes=5)
            everyone = gap.agreed(everyone, found)
        better = solve_exact(everyone, feasible_edges(generate(everyone)))
        assert violations(everyone, better.edges) == []
        placed = {e.lot_id for e in better.edges}
        # A yes brings out every lot that the questions were about, and more weight leaves than before.
        assert set(questions) <= placed
        if questions:
            assert better.objective.mass_g > plan.objective.mass_g
    assert asked >= 5


def test_the_forecast_already_knows_who_would_be_asked(demo):
    demo.activate()
    demo.confirm("supplier-a", demo.write("supplier-a", "P", "We need AED 100 for the panels"))
    lot = demo.rows(MaterialLot, MaterialLot.code == "P")[0]
    (found,) = [b for b in _backups(demo) if b.lot_id == str(lot.id) and b.failure == "buyer"]
    assert found.edge is None
    assert (found.gap.role, found.gap.value) == (Role.SUPPLIER, 9_500)
    demo.cancel("recipient-a", "P")
    assert [values(a) for a in demo.asks("OPEN")] == [("asking_price_fils", "AED 100", "AED 95")]


def _backups(demo: Driver):
    def look(ctx):
        return backup.find_all(build_snapshot(ctx.session, ctx.op, ctx.policy, ctx.now))

    return demo.act("coordinator", look)
