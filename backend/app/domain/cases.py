"""Exception cases: problems the agent hands to a named person instead of guessing."""

import uuid
from datetime import datetime

from sqlalchemy import select

from app.domain.context import Ctx
from app.domain.enums import CaseState, CaseType, Role
from app.persistence.models import ExceptionCase


def find_open(ctx: Ctx, type_: CaseType, entity_id: uuid.UUID) -> ExceptionCase | None:
    return ctx.session.scalars(
        select(ExceptionCase).where(
            ExceptionCase.operation_id == ctx.op.id,
            ExceptionCase.type == type_,
            ExceptionCase.entity_id == entity_id,
            ExceptionCase.state == CaseState.OPEN,
        )
    ).one_or_none()


def open_case(
    ctx: Ctx,
    type_: CaseType,
    entity,
    *,
    summary: str,
    suggestion: str,
    reasons: list[str] | None = None,
    lot_id: uuid.UUID | None = None,
    role: Role = Role.COORDINATOR,
    urgency: str = "high",
    due_at: datetime | None = None,
) -> ExceptionCase:
    """Open a case, or refresh the one already open for the same problem."""
    existing = find_open(ctx, type_, entity.id)
    if existing:
        if existing.summary != summary:
            existing.summary, existing.suggestion, existing.reasons = summary, suggestion, reasons or []
        return existing
    case = ExceptionCase(
        id=uuid.uuid4(),
        operation_id=ctx.op.id,
        type=type_,
        urgency=urgency,
        entity_type=entity.__tablename__,
        entity_id=entity.id,
        lot_id=lot_id,
        reasons=reasons or [],
        summary=summary,
        suggestion=suggestion,
        assigned_role=role,
        due_at=due_at,
        opened_at=ctx.now,
    )
    ctx.session.add(case)
    ctx.emit(
        "CASE_OPENED", case, summary, lot_id=lot_id, reason=reasons[0] if reasons else None, case_type=type_
    )
    return case


def close_case(ctx: Ctx, case: ExceptionCase, resolution: str) -> None:
    case.state = CaseState.RESOLVED
    case.resolved_at = ctx.now
    case.resolved_by = ctx.actor.user_id if ctx.actor else None
    case.resolution = resolution
    ctx.emit("CASE_RESOLVED", case, f"Closed: {case.summary} ({resolution})", lot_id=case.lot_id)


def settle(ctx: Ctx, type_: CaseType, entity_id: uuid.UUID, note: str) -> None:
    """Close a case because the problem went away."""
    case = find_open(ctx, type_, entity_id)
    if case:
        close_case(ctx, case, note)
