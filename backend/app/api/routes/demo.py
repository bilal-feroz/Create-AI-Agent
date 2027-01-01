"""Demo-only endpoints. In pilot mode every one of them answers 404."""

import uuid
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import AwareDatetime, BaseModel, Field, model_validator
from sqlalchemy import select

from app.api import tokens
from app.api.access import Ack, CurrentUser, demo_only, read, write
from app.api.limits import once_more
from app.config import get_settings
from app.domain import operations, schedule
from app.domain.context import Ctx
from app.domain.enums import Role
from app.domain.errors import Forbidden, Invalid, NotFound
from app.fixtures import seed
from app.fixtures.examples import EXAMPLES, Example
from app.fixtures.scenarios import DEFAULT, SCENARIOS, Scenario
from app.persistence.db import unit_of_work
from app.persistence.models import Membership, Operation, User
from app.worker import on_request

router = APIRouter(tags=["demo"], dependencies=[Depends(demo_only)])


class DemoOperation(BaseModel):
    operation_id: uuid.UUID


class NewDemo(BaseModel):
    scenario: Literal["hall", "stage", "ballroom", "majlis"] = DEFAULT


class Persona(BaseModel):
    handle: str
    name: str
    role: str
    organization: str


class DemoLogin(BaseModel):
    operation_id: uuid.UUID
    handle: Annotated[str, Field(max_length=60)]


class SessionView(BaseModel):
    token: str
    expires_at: int
    persona: Persona


class ClockAdvance(BaseModel):
    """Give exactly one of these."""

    operation_id: uuid.UUID
    to: AwareDatetime | None = None
    minutes: Annotated[int, Field(gt=0, le=120)] | None = None
    to_next_due: bool = False

    @model_validator(mode="after")
    def exactly_one(self):
        if sum((self.to is not None, self.minutes is not None, self.to_next_due)) != 1:
            raise ValueError("give one of: to, minutes, to_next_due")
        return self


def _synthetic(session, operation_id: uuid.UUID) -> Operation:
    op = session.get(Operation, operation_id)
    if op is None or not op.synthetic:
        raise NotFound("OPERATION_NOT_FOUND", "No such demo")
    return op


@router.post("/demo/operations", status_code=201)
def new_demo(request: Request, body: NewDemo | None = None) -> DemoOperation:
    """A fresh private copy of one synthetic scenario. Copies are deleted after a day."""
    busy = "Many demos were opened from your network in the last hour. Please try again later."
    once_more(request, "demo", get_settings().demos_per_visitor, busy)
    on_request.tidy()
    with unit_of_work() as s:
        return DemoOperation(operation_id=seed.new_copy(s, body.scenario if body else DEFAULT))


@router.get("/demo/scenarios")
def scenarios() -> list[Scenario]:
    """The evenings to choose from, and the trouble each one brings."""
    return SCENARIOS


@router.get("/demo/examples")
def examples() -> list[Example]:
    """Made-up messages to try the reading with."""
    return [example for example, _ in EXAMPLES]


@router.get("/demo/operations/{operation_id}/personas")
def personas(operation_id: uuid.UUID) -> list[Persona]:
    with unit_of_work() as s:
        _synthetic(s, operation_id)
        members = s.scalars(select(Membership).where(Membership.operation_id == operation_id)).all()
        order = {role: n for n, role in enumerate(Role)}
        members = sorted(members, key=lambda x: (order[Role(x.role)], x.user.handle))
        return [_persona(x.user, x.role) for x in members]


def _persona(user: User, role: str) -> Persona:
    return Persona(handle=user.handle, name=user.display_name, role=role, organization=user.organization.name)


@router.post("/auth/demo-login")
def demo_login(body: DemoLogin) -> SessionView:
    """Sign in as one synthetic person. Only seeded people in a synthetic operation can be used."""
    with unit_of_work() as s:
        _synthetic(s, body.operation_id)
        member = s.scalars(
            select(Membership)
            .join(User, User.id == Membership.user_id)
            .where(Membership.operation_id == body.operation_id, User.handle == body.handle, User.synthetic)
        ).one_or_none()
        if member is None:
            raise NotFound("PERSONA_NOT_FOUND", "No such demo person")
        token, expires = tokens.issue(member.user_id, body.operation_id)
        return SessionView(token=token, expires_at=expires, persona=_persona(member.user, member.role))


@router.post("/demo/reset")
def reset(body: DemoOperation, who: CurrentUser) -> DemoOperation:
    with read(who, body.operation_id) as view:
        if view.actor.role != Role.COORDINATOR:
            raise Forbidden("ROLE_NOT_ALLOWED", "Only the coordinator can reset the demo")
    with unit_of_work() as s:
        scenario = _synthetic(s, body.operation_id).scenario or DEFAULT
        return DemoOperation(operation_id=seed.seed_scenario(s, body.operation_id, scenario))


@router.post("/demo/clock/advance")
def advance(body: ClockAdvance, request: Request, who: CurrentUser) -> Ack:
    def move(ctx: Ctx) -> Operation:
        ctx.require_role(Role.COORDINATOR)
        operations.advance_clock(ctx, _target(ctx, body))
        return ctx.op

    return write(request, who, body.operation_id, body, move)


def _target(ctx: Ctx, body: ClockAdvance) -> datetime:
    if body.to is not None:
        return body.to
    if body.minutes is not None:
        return ctx.now + timedelta(minutes=body.minutes)
    due = schedule.next_due(ctx.session, ctx.op, ctx.now)
    if due is None:
        raise Invalid("NOTHING_DUE", "Nothing else is scheduled")
    return min(due.at, ctx.now + operations.MAX_ADVANCE)
