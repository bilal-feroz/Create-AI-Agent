"""Drives a demo operation as its real participants, one authorised action at a time."""

from datetime import datetime

from sqlalchemy import func, select, text

from app.agent.replies import by_rules
from app.domain import asks, custody, inbox, offers, operations, proposals
from app.domain.codes import handover_code
from app.domain.context import Actor, Ctx, lock_operation
from app.domain.enums import ActorKind, Decision, Role
from app.fixtures.canonical import at
from app.persistence.db import unit_of_work
from app.persistence.models import (
    Ask,
    Demand,
    DomainEvent,
    ExceptionCase,
    Hold,
    MaterialLot,
    Membership,
    Message,
    Offer,
    Operation,
    PlanRun,
    Proposal,
    Shipment,
    User,
)
from app.worker.runner import Worker


class Driver:
    def __init__(self, op_id):
        self.op_id = op_id
        self.worker = Worker("test-worker")

    def actor(self, handle: str) -> Actor:
        with unit_of_work() as s:
            user, role = s.execute(
                select(User, Membership.role)
                .join(Membership, Membership.user_id == User.id)
                .where(User.handle == handle, Membership.operation_id == self.op_id)
            ).one()
            return Actor(user.id, user.organization_id, Role(role), user.display_name)

    def act(self, handle: str, fn, *args, **kwargs):
        """Run one domain action as this person in its own transaction."""
        actor = self.actor(handle)
        kind = ActorKind.REVIEW if actor.role == Role.REVIEWER else ActorKind.PARTICIPANT
        with unit_of_work() as s:
            ctx = lock_operation(s, self.op_id, kind=kind, actor=actor)
            return fn(ctx, *args, **kwargs)

    def work(self) -> int:
        return self.worker.run_until_idle()

    def activate(self):
        self.act("coordinator", operations.activate)
        self.work()

    def clock(self, hhmm: str | datetime, *, work: bool = True):
        target = at(hhmm) if isinstance(hhmm, str) else hhmm
        self.act("coordinator", operations.advance_clock, target)
        if work:
            self.work()

    def offer(self, lot: str, *, state: str | None = None) -> Offer:
        """The latest offer for a lot."""
        with unit_of_work() as s:
            query = (
                select(Offer)
                .join(MaterialLot, MaterialLot.id == Offer.lot_id)
                .where(Offer.operation_id == self.op_id, MaterialLot.code == lot)
                .order_by(Offer.attempt.desc())
                .limit(1)
            )
            return s.scalars(query.where(Offer.state == state) if state else query).one()

    def parties(self, offer: Offer) -> tuple[str, str, str]:
        supplier = "supplier-a" if offer.terms["lot"] in "PS" else "supplier-b"
        return supplier, f"recipient-{offer.terms['need'].lower()}", "dispatcher"

    def decide(self, handle: str, offer: Offer, decision=Decision.ACCEPT, *, terms_hash=None, reason=None):
        return self.act(
            handle,
            lambda ctx: offers.decide(
                ctx, ctx.session.get(Offer, offer.id), decision, terms_hash or offer.terms_hash, reason
            ),
        )

    def accept_all(self, *lots: str, work: bool = True):
        for lot in lots:
            offer = self.offer(lot)
            for handle in self.parties(offer):
                self.decide(handle, offer)
        if work:
            self.work()

    def write(self, handle: str, lot: str, text: str) -> Proposal | None:
        """Answer the newest message about a lot in free text. Returns what the agent suggests, if anything."""
        offer, org = self.offer(lot), self.actor(handle).org_id

        def reply(ctx):
            about = select(Message).where(Message.offer_id == offer.id, Message.target_org_id == org)
            note = ctx.session.scalars(about.order_by(Message.recorded_at.desc()).limit(1)).one()
            earlier = inbox.unfinished(ctx, offer)
            read = by_rules(f"{earlier}\n{text}" if earlier else text, proposals.situation(ctx, offer))
            written = inbox.reply(ctx, note, text, read)
            ctx.session.flush()
            answer = select(Message.id).where(Message.reply_to_id == written.id)
            return ctx.session.scalars(select(Proposal).where(Proposal.message_id.in_(answer))).one_or_none()

        return self.act(handle, reply)

    def last_answer(self, handle: str) -> str:
        """What the agent last wrote back to this person."""
        org = self.actor(handle).org_id
        with unit_of_work() as s:
            query = select(Message.body).where(
                Message.operation_id == self.op_id, Message.target_org_id == org, Message.template == "reply_info"
            )
            return s.scalars(query.order_by(Message.recorded_at.desc()).limit(1)).one()

    def confirm(self, handle: str, proposal: Proposal, *, work: bool = True) -> None:
        self.act(handle, lambda ctx: proposals.confirm(ctx, ctx.session.get(Proposal, proposal.id)))
        if work:
            self.work()

    def asks(self, state: str | None = None) -> list[Ask]:
        """What the agent asked people for, oldest first."""
        return sorted((a for a in self.rows(Ask) if state in (None, a.state)), key=lambda a: a.code)

    def answer(self, handle: str, ask: Ask, yes: bool, *, work: bool = True) -> Ask:
        done = self.act(handle, lambda ctx: asks.answer(ctx, ctx.session.get(Ask, ask.id), yes))
        if work:
            self.work()
        return done

    def cancel(self, handle: str, lot: str, reason="plans changed"):
        offer = self.offer(lot)
        self.act(handle, lambda ctx: offers.cancel(ctx, ctx.session.get(Offer, offer.id), reason))
        self.work()

    def shipment(self, lot: str) -> Shipment:
        offer = self.offer(lot)
        with unit_of_work() as s:
            return s.scalars(select(Shipment).where(Shipment.offer_id == offer.id)).one()

    def pickup(self, handle: str, lot: str, **changes):
        shipment = self.shipment(lot)
        values = {
            "code": handover_code(shipment.id, "pickup"),
            "lot_code": lot,
            "quantity": shipment.quantity,
            **changes,
        }
        return self.act(
            handle, lambda ctx: custody.attest_pickup(ctx, ctx.session.get(Shipment, shipment.id), **values)
        )

    def deliver(self, handle: str, lot: str, **changes):
        shipment = self.shipment(lot)
        values = {"code": handover_code(shipment.id, "delivery"), "lot_code": lot, "quantity": shipment.quantity}
        if handle.startswith("recipient"):
            reference = self.offer(lot).terms["procurement_reference"]
            values |= {
                "condition": "GOOD",
                "procurement_reference": reference,
                "intended_use": "Next stand build",
            }
        return self.act(
            handle,
            lambda ctx: custody.attest_delivery(
                ctx, ctx.session.get(Shipment, shipment.id), **{**values, **changes}
            ),
        )

    def run_to_booked(self):
        self.activate()
        self.accept_all("P", "S", "T")

    def state_of(self, lot: str) -> str:
        with unit_of_work() as s:
            return s.scalars(
                select(MaterialLot.state).where(MaterialLot.operation_id == self.op_id, MaterialLot.code == lot)
            ).one()

    def rows(self, model, *where):
        with unit_of_work() as s:
            return s.scalars(select(model).where(model.operation_id == self.op_id, *where)).all()

    def last_plan(self) -> PlanRun:
        """The newest plan by its number: the database returns rows in no particular order."""
        return max(self.rows(PlanRun), key=lambda plan: plan.number)

    def count(self, model, *where) -> int:
        with unit_of_work() as s:
            return s.scalar(
                select(func.count()).select_from(model).where(model.operation_id == self.op_id, *where)
            )

    def demand(self, code: str) -> Demand:
        return self.rows(Demand, Demand.code == code)[0]

    def event_types(self) -> list[str]:
        with unit_of_work() as s:
            return list(
                s.scalars(
                    select(DomainEvent.type)
                    .where(DomainEvent.operation_id == self.op_id)
                    .order_by(DomainEvent.seq)
                )
            )

    def sql(self, statement: str, **values) -> None:
        """Break something on purpose. Only for tests of how the system reacts."""
        with unit_of_work() as s:
            s.execute(text(statement), {"op": self.op_id, **values})

    def open_cases(self, type_: str | None = None) -> list[ExceptionCase]:
        found = self.rows(ExceptionCase, ExceptionCase.state == "OPEN")
        return [c for c in found if type_ is None or c.type == type_]

    def operation(self) -> Operation:
        with unit_of_work() as s:
            return s.get(Operation, self.op_id)


def active_mass(driver: Driver, state: str) -> int:
    with unit_of_work() as s:
        return s.scalar(
            select(func.coalesce(func.sum(Offer.mass_g), 0))
            .join(Hold, Hold.offer_id == Offer.id)
            .where(Hold.operation_id == driver.op_id, Hold.state == state)
        )


__all__ = ["Ctx", "Driver", "active_mass"]
