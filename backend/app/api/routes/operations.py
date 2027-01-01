import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from app.agent.snapshot import build_snapshot
from app.api import schemas as v
from app.api.access import Ack, CurrentUser, operation_of, read, write
from app.api.views import SnapshotBuilder, system_view, tag_of
from app.config import get_settings
from app.domain import metrics, operations
from app.domain.context import Ctx, active_policy, operation_now
from app.domain.enums import SAFE_CATEGORIES, Category, OperationState, Role
from app.domain.errors import Conflict, Forbidden, NotFound
from app.domain.facts import Fils, PositiveInt, Text
from app.persistence.db import unit_of_work
from app.persistence.models import (
    CarrierSlot,
    Demand,
    DomainEvent,
    Gate,
    MaterialLot,
    Membership,
    Operation,
    OperationPolicy,
    PlanEdge,
    PlanRun,
    RouteAssumption,
    User,
)
from app.planner import backup
from app.planner.feasibility import clock
from app.planner.types import LockedUse
from app.worker import on_request

router = APIRouter(tags=["operations"])


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PolicyInput(Strict):
    allowed_categories: Annotated[list[Category], Field(min_length=1)] = sorted(SAFE_CATEGORIES)
    clearance_buffer_minutes: PositiveInt = 15
    offer_ttl_minutes: PositiveInt = 15
    min_notice_minutes: PositiveInt = 10
    min_decision_minutes: PositiveInt = 3
    max_offer_attempts: PositiveInt = 2
    operation_budget_fils: Fils
    auto_authority_fils: Fils
    transaction_cap_fils: Fils
    cancellation_fee_fils: Fils = 0

    @model_validator(mode="after")
    def only_safe(self):
        if unsafe := set(self.allowed_categories) - SAFE_CATEGORIES:
            raise ValueError(f"never allowed: {', '.join(sorted(unsafe))}")
        return self


class GateInput(Strict):
    code: Text
    opens_at: AwareDatetime
    closes_at: AwareDatetime
    capacity: PositiveInt = 1

    @model_validator(mode="after")
    def in_order(self):
        if self.closes_at <= self.opens_at:
            raise ValueError("closes_at must be after opens_at")
        return self


class RouteInput(Strict):
    gate_code: Text
    destination: Text
    travel_minutes: PositiveInt
    source: Text


class MemberInput(Strict):
    handle: Text
    role: Role


class OperationInput(Strict):
    label: Text
    starts_at: AwareDatetime
    clearance_deadline: AwareDatetime
    policy: PolicyInput
    gates: Annotated[list[GateInput], Field(min_length=1)]
    routes: list[RouteInput] = []
    members: list[MemberInput] = []

    @model_validator(mode="after")
    def in_order(self):
        if self.clearance_deadline <= self.starts_at:
            raise ValueError("clearance_deadline must be after starts_at")
        return self


class PolicyChange(Strict):
    operation_budget_fils: Fils | None = None
    auto_authority_fils: Fils | None = None
    transaction_cap_fils: Fils | None = None
    offer_ttl_minutes: PositiveInt | None = None


class PauseInput(Strict):
    reason: Text


@router.get("/operations")
def list_operations(who: CurrentUser) -> list[v.OperationSummary]:
    with unit_of_work() as s:
        query = select(Operation, Membership.role).join(Membership).where(Membership.user_id == who.user_id)
        if who.operation_id:
            query = query.where(Operation.id == who.operation_id)
        rows = s.execute(query.order_by(Operation.clearance_deadline)).all()
        keys = ("id", "label", "state", "synthetic", "clearance_deadline")
        return [v.OperationSummary(**{k: getattr(op, k) for k in keys}, role=role) for op, role in rows]


@router.post("/operations", status_code=201)
def create_operation(body: OperationInput, who: CurrentUser) -> Ack:
    """Start a real or synthetic operation. The creator becomes its coordinator."""
    demo = get_settings().app_mode == "demo"
    with unit_of_work() as s:
        runs_one = s.scalar(
            select(Membership.id)
            .where(Membership.user_id == who.user_id, Membership.role == Role.COORDINATOR)
            .limit(1)
        )
        if runs_one is None:
            raise Forbidden("ROLE_NOT_ALLOWED", "Only a coordinator can create an operation")
        if who.operation_id:
            raise Conflict("DEMO_SESSION", "A demo session is limited to its own operation")
        op = Operation(
            id=uuid.uuid4(),
            label=body.label,
            synthetic=demo,
            state=OperationState.DRAFT,
            starts_at=body.starts_at,
            clearance_deadline=body.clearance_deadline,
            clock_mode="simulated" if demo else "real",
            simulated_now=body.starts_at if demo else None,
        )
        s.add(op)
        s.flush()
        s.add(OperationPolicy(id=uuid.uuid4(), operation_id=op.id, version=1, **body.policy.model_dump()))
        s.add_all(Gate(id=uuid.uuid4(), operation_id=op.id, **g.model_dump()) for g in body.gates)
        s.add_all(RouteAssumption(id=uuid.uuid4(), operation_id=op.id, **r.model_dump()) for r in body.routes)
        s.add(Membership(id=uuid.uuid4(), operation_id=op.id, user_id=who.user_id, role=Role.COORDINATOR))
        for member in body.members:
            user = s.scalars(select(User).where(User.handle == member.handle)).one_or_none()
            if user is None or user.id == who.user_id:
                raise NotFound("USER_NOT_FOUND", f"No such user: {member.handle}")
            s.add(Membership(id=uuid.uuid4(), operation_id=op.id, user_id=user.id, role=member.role))
        s.flush()
        return Ack(id=op.id, state=op.state)


@router.get("/operations/{operation_id}")
def get_operation(operation_id: uuid.UUID, who: CurrentUser) -> v.OperationView:
    with read(who, operation_id) as view:
        return SnapshotBuilder(view).operation()


@router.get("/operations/{operation_id}/snapshot", responses={204: {"description": "Nothing new since `have`"}})
def snapshot(operation_id: uuid.UUID, who: CurrentUser, have: str | None = None) -> v.Snapshot:
    """Everything the viewer may see, read from the database at this moment.

    `have` is the tag of the snapshot the page already shows. If that is still right, the answer is empty.
    """

    def look() -> tuple[int, v.Snapshot | None]:
        with read(who, operation_id) as view:
            system = system_view(view.session, operation_id)
            same = have is not None and have == tag_of(view.op, system)
            return system.tasks_waiting, None if same else SnapshotBuilder(view).build(system)

    waiting, found = look()
    if waiting and on_request.catch_up(operation_id):
        _, found = look()
    return found or Response(status_code=204)


@router.get("/operations/{operation_id}/metrics")
def get_metrics(operation_id: uuid.UUID, who: CurrentUser) -> metrics.Metrics:
    with read(who, operation_id) as view:
        view.require_overseer()
        return metrics.compute(view.session, view.op, operation_now(view.op))


@router.get("/operations/{operation_id}/events")
def events(
    operation_id: uuid.UUID,
    who: CurrentUser,
    after: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 500,
) -> list[v.EventView]:
    with read(who, operation_id) as view:
        view.require_overseer()
        members = view.session.scalars(select(Membership).where(Membership.operation_id == operation_id))
        names = {x.user_id: x.user.display_name for x in members}
        rows = view.session.scalars(
            select(DomainEvent)
            .where(DomainEvent.operation_id == operation_id, DomainEvent.seq > after)
            .order_by(DomainEvent.seq)
            .limit(limit)
        )
        keys = [k for k in v.EventView.model_fields if k != "actor"]
        return [v.EventView(**{k: getattr(e, k) for k in keys}, actor=names.get(e.actor_id)) for e in rows]


@router.post("/operations/{operation_id}/activate")
def activate(operation_id: uuid.UUID, request: Request, who: CurrentUser) -> Ack:
    def action(ctx: Ctx):
        operations.activate(ctx)
        return ctx.op

    return write(request, who, operation_id, None, action)


@router.post("/operations/{operation_id}/pause")
def pause(operation_id: uuid.UUID, body: PauseInput, request: Request, who: CurrentUser) -> Ack:
    def action(ctx: Ctx):
        operations.pause(ctx, body.reason)
        return ctx.op

    return write(request, who, operation_id, body, action)


@router.post("/operations/{operation_id}/reconcile")
def reconcile(operation_id: uuid.UUID, request: Request, who: CurrentUser) -> Ack:
    def action(ctx: Ctx):
        operations.reconcile(ctx)
        return ctx.op

    return write(request, who, operation_id, None, action)


class DeadlineInput(Strict):
    to: AwareDatetime


@router.get("/operations/{operation_id}/deadline")
def try_deadline(operation_id: uuid.UUID, to: AwareDatetime, who: CurrentUser) -> list[v.DeadlineTrip]:
    """What would happen to the booked trips if the venue closed at this time. Changes nothing."""
    with read(who, operation_id) as view:
        view.require_overseer()
        now = operation_now(view.op)
        snapshot = build_snapshot(view.session, view.op, active_policy(view.session, operation_id), now)
        kept, late = backup.with_deadline(snapshot, to.astimezone(now.tzinfo))
        lots = {x.id: x.code for x in snapshot.lots}
        places = {x.id: x.location for x in snapshot.demands}

        def trip(used: LockedUse) -> v.DeadlineTrip:
            edge = late.get(used.lot_id)
            other = f"{places[edge.demand_id]} with {edge.vehicle} at {clock(edge.pickup_start)}" if edge else None
            return v.DeadlineTrip(
                lot=lots[used.lot_id], destination=places[used.demand_id], pickup_end=used.pickup_end,
                fits=used.lot_id not in late, instead=other,
            )  # fmt: skip

        return [trip(u) for u in snapshot.locked if u in kept or u.lot_id in late]


@router.post("/operations/{operation_id}/deadline")
def move_deadline(operation_id: uuid.UUID, body: DeadlineInput, request: Request, who: CurrentUser) -> Ack:
    def action(ctx: Ctx):
        operations.move_deadline(ctx, body.to)
        return ctx.op

    return write(request, who, operation_id, body, action)


@router.post("/operations/{operation_id}/policy")
def change_policy(operation_id: uuid.UUID, body: PolicyChange, request: Request, who: CurrentUser) -> Ack:
    def action(ctx: Ctx):
        operations.change_policy(ctx, body.model_dump(exclude_none=True))
        return ctx.op

    return write(request, who, operation_id, body, action)


@router.post("/operations/{operation_id}/plan", status_code=202)
def request_plan(operation_id: uuid.UUID, request: Request, who: CurrentUser) -> Ack:
    """Ask the agent to look again now. It also replans by itself whenever something changes."""

    def action(ctx: Ctx):
        ctx.require_role(Role.COORDINATOR)
        ctx.require_active()
        ctx.request_replan("Requested by the coordinator")
        return ctx.op

    return write(request, who, operation_id, None, action)


@router.get("/operations/{operation_id}/plans")
def plans(operation_id: uuid.UUID, who: CurrentUser) -> list[v.PlanView]:
    with read(who, operation_id) as view:
        view.require_overseer()
        rows = view.session.scalars(
            select(PlanRun).where(PlanRun.operation_id == operation_id).order_by(PlanRun.number)
        )
        return [v.PlanView(**{k: getattr(p, k) for k in v.PlanView.model_fields}) for p in rows]


@router.get("/plans/{plan_id}/candidates")
def candidates(plan_id: uuid.UUID, who: CurrentUser) -> list[v.CandidateView]:
    """Every trip the planner looked at, with the measured reason each refused one failed."""
    with read(who, operation_of(PlanRun, plan_id, "plan")) as view:
        view.require_overseer()
        rows = view.session.execute(
            select(PlanEdge, MaterialLot.code, Demand.code, CarrierSlot.code)
            .join(MaterialLot, MaterialLot.id == PlanEdge.lot_id)
            .outerjoin(Demand, Demand.id == PlanEdge.demand_id)
            .outerjoin(CarrierSlot, CarrierSlot.id == PlanEdge.slot_id)
            .where(PlanEdge.plan_run_id == plan_id)
            .order_by(PlanEdge.position)
        )
        keys = ("lot_id", "feasible", "selected", "findings", "note", "landed_fils", "mass_g", "slack_minutes")
        return [
            v.CandidateView(lot=lot, need=need, slot=slot, **{k: getattr(e, k) for k in keys})
            for e, lot, need, slot in rows
        ]
