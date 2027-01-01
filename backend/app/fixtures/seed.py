"""Create or reset the synthetic demo operation.

    python -m app.fixtures.seed --scenario hall --demo-only

Records are created through the same domain functions people use, so nothing skips a check.
Only synthetic operations can be reset.
"""

import argparse
import sys
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.agent.extraction import bounded
from app.agent.extraction.draft import Day
from app.config import get_settings
from app.domain import intake
from app.domain.context import Actor, lock_operation
from app.domain.enums import ActorKind, OperationState, Role
from app.domain.errors import Forbidden, TooMany
from app.domain.facts import DemandFacts, LotFacts, SlotFacts
from app.fixtures.parts import SOURCE
from app.fixtures.scenarios import DATA, DEFAULT
from app.persistence import models as m
from app.persistence.db import unit_of_work

NAMESPACE = uuid.UUID("6f1b0a52-6d0f-4c55-9a53-0f5a3e1f2027")


KEEP_FOR = timedelta(hours=24)
IDLE_AFTER = timedelta(hours=1)
MAX_COPIES = 200


def fixed_id(*parts: str, within: uuid.UUID = NAMESPACE) -> uuid.UUID:
    """The same record gets the same id on every reset."""
    return uuid.uuid5(within, ":".join(parts))


OPERATION_ID = fixed_id("operation", "canonical")

# Children first, so foreign keys never block a reset.
OWNED = (
    m.Ask, m.Evidence, m.Shipment, m.Acceptance, m.Hold, m.Proposal, m.Message, m.ExceptionCase, m.Offer,
    m.PlanEdge, m.PlanRun, m.OutboxTask, m.IdempotencyRecord, m.DomainEvent, m.MaterialLot, m.Demand,
    m.CarrierSlot, m.Vehicle, m.RawSubmission, m.RouteAssumption, m.Gate, m.OperationPolicy, m.Membership,
)  # fmt: skip


def clear(session: Session, operation_id: uuid.UUID) -> None:
    op = session.scalars(select(m.Operation).where(m.Operation.id == operation_id).with_for_update()).one_or_none()
    if op is None:
        return
    if not op.synthetic:
        raise Forbidden("NOT_SYNTHETIC", "Only a synthetic operation can be reset")
    session.execute(text("set local aftershow.demo_reset = 'on'"))
    offers = select(m.Offer.id).where(m.Offer.operation_id == operation_id)
    runs = select(m.PlanRun.id).where(m.PlanRun.operation_id == operation_id)
    session.execute(text("update message set reply_to_id = null where operation_id = :id"), {"id": operation_id})
    session.execute(text("update offer set supersedes_id = null where operation_id = :id"), {"id": operation_id})
    for model in OWNED:
        if model is m.Acceptance:
            where = m.Acceptance.offer_id.in_(offers)
        elif model is m.PlanEdge:
            where = m.PlanEdge.plan_run_id.in_(runs)
        else:
            where = model.operation_id == operation_id
        session.execute(delete(model).where(where))
    session.execute(delete(m.Operation).where(m.Operation.id == operation_id))
    session.flush()
    session.expunge_all()


def _people(session: Session, operation_id: uuid.UUID, people: list[tuple]) -> dict[str, Actor]:
    actors = {}
    # The people are shared by all copies, and two first visitors may create them at the same moment.
    orgs = [{"id": fixed_id("org", name), "name": name} for name in sorted({p[2] for p in people})]
    session.execute(insert(m.Organization).on_conflict_do_nothing(), orgs)
    users = [
        {
            "id": fixed_id("user", handle),
            "handle": handle,
            "display_name": name,
            "organization_id": fixed_id("org", org_name),
            "synthetic": True,
        }
        for handle, name, org_name, _ in people
    ]
    session.execute(insert(m.User).on_conflict_do_nothing(), users)
    for handle, name, org_name, role in people:
        org_id, user_id = fixed_id("org", org_name), fixed_id("user", handle)
        session.add(m.Membership(id=uuid.uuid4(), operation_id=operation_id, user_id=user_id, role=role))
        actors[handle] = Actor(user_id, org_id, Role(role), name)
    session.flush()
    return actors


def seed_scenario(
    session: Session, operation_id: uuid.UUID = OPERATION_ID, scenario: str = DEFAULT, *, confirmed: bool = True
) -> uuid.UUID:
    fx = DATA[scenario]
    clear(session, operation_id)
    session.add(
        m.Operation(
            id=operation_id,
            label=fx.LABEL,
            scenario=scenario,
            synthetic=True,
            timezone="Asia/Dubai",
            state=OperationState.DRAFT,
            starts_at=fx.START,
            clearance_deadline=fx.DEADLINE,
            clock_mode="simulated",
            simulated_now=fx.START,
            escalation_contact="Venue Coordinator",
        )
    )
    session.flush()
    people = _people(session, operation_id, fx.PEOPLE)
    session.add(m.OperationPolicy(id=uuid.uuid4(), operation_id=operation_id, version=1, **fx.POLICY))
    session.add_all(m.Gate(id=uuid.uuid4(), operation_id=operation_id, **g) for g in fx.GATES)
    session.add_all(
        m.RouteAssumption(id=uuid.uuid4(), operation_id=operation_id, source=SOURCE, **r) for r in fx.ROUTES
    )
    session.flush()
    day = Day(fx.START.date(), "Asia/Dubai")

    def act(handle: str):
        return lock_operation(session, operation_id, kind=ActorKind.PARTICIPANT, actor=people[handle])

    skip = {"code", "owner", "text", "dims", "tolerance"}
    for row in fx.LOTS:
        ctx = act(row["owner"])
        submission = intake.record_submission(ctx, "lot", row["text"], bounded.read("lot", row["text"], day))
        lot = intake.create_lot(
            ctx,
            row["title"],
            code=row["code"],
            submission_id=submission.id,
            fixed_id=fixed_id("lot", row["code"], within=operation_id),
        )
        if confirmed:
            sides = dict(zip(("length_mm", "width_mm", "height_mm"), row["dims"] or (None,) * 3, strict=True))
            facts = {k: v for k, v in row.items() if k not in skip}
            intake.confirm_lot(ctx, lot, LotFacts(**facts, **sides))
    for row in fx.DEMANDS:
        ctx = act(row["owner"])
        submission = intake.record_submission(ctx, "demand", row["text"], bounded.read("demand", row["text"], day))
        demand = intake.create_demand(
            ctx, row["title"], code=row["code"], submission_id=submission.id,
            fixed_id=fixed_id("demand", row["code"], within=operation_id),
        )  # fmt: skip
        if confirmed:
            sides = dict(zip(("length_mm", "width_mm", "height_mm"), row["dims"], strict=True))
            tol = dict(zip(("tol_length_mm", "tol_width_mm", "tol_height_mm"), row["tolerance"], strict=True))
            facts = {k: v for k, v in row.items() if k not in skip}
            intake.confirm_demand(ctx, demand, DemandFacts(**facts, **sides, **tol, handling_confirmed=True))
    for row in fx.SLOTS:
        ctx = act(row.get("owner", "dispatcher"))
        facts = SlotFacts(**{k: v for k, v in row.items() if k not in skip})
        slot = intake.create_slot(
            ctx, facts, code=row["code"], fixed_id=fixed_id("slot", row["code"], within=operation_id)
        )
        if confirmed:
            intake.confirm_slot(ctx, slot)
    return operation_id


def _copies():
    return select(m.Operation.id).where(
        m.Operation.synthetic, m.Operation.scenario.is_not(None), m.Operation.id != OPERATION_ID
    )


def remove_old_copies(session: Session, limit: int = 20) -> int:
    """Delete copies older than a day, with everything people wrote in them. The worker does this by itself."""
    old = m.Operation.created_at < datetime.now(UTC) - KEEP_FOR
    found = session.scalars(_copies().where(old).order_by(m.Operation.created_at).limit(limit)).all()
    for operation_id in found:
        clear(session, operation_id)
    return len(found)


def new_copy(session: Session, scenario: str = DEFAULT) -> uuid.UUID:
    """A private copy of the demo, so two visitors never disturb each other.

    When there are too many, a copy nobody has touched for an hour makes room. One in use is never deleted.
    """
    if session.scalar(select(func.count()).select_from(_copies().subquery())) >= MAX_COPIES:
        touched = (
            select(func.max(m.DomainEvent.recorded_at))
            .where(m.DomainEvent.operation_id == m.Operation.id)
            .correlate(m.Operation)
            .scalar_subquery()
        )
        last = func.coalesce(touched, m.Operation.created_at)
        idle = session.scalar(_copies().where(last < datetime.now(UTC) - IDLE_AFTER).order_by(last).limit(1))
        if idle is None:
            raise TooMany("DEMO_FULL", "All demo copies are in use. Please try again in a while.")
        clear(session, idle)
    return seed_scenario(session, uuid.uuid4(), scenario)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=list(DATA), default=DEFAULT)
    parser.add_argument("--demo-only", action="store_true", help="required: confirms synthetic data is expected")
    parser.add_argument("--if-missing", action="store_true", help="do nothing when it already exists")
    args = parser.parse_args()
    if not args.demo_only or get_settings().app_mode != "demo":
        sys.exit("Refusing to seed: pass --demo-only and run with APP_MODE=demo")
    with unit_of_work() as session:
        if args.if_missing and session.get(m.Operation, OPERATION_ID):
            print("Demo operation already exists")
            return
        print(f"Seeded synthetic operation {seed_scenario(session, scenario=args.scenario)}")


if __name__ == "__main__":
    main()
