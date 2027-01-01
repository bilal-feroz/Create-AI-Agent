"""Plan, check and act. The search runs without locks; its result is only used if nothing changed."""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.agent.snapshot import build_snapshot
from app.domain import asks, cases, offers
from app.domain.context import Ctx, active_policy, operation_now
from app.domain.enums import CaseType, LotState, OperationState, TaskState, TaskType
from app.domain.reasons import Reason
from app.persistence.models import MaterialLot, Operation, OutboxTask, PlanEdge, PlanRun
from app.planner import gap as gap_search
from app.planner.candidates import closest, feasible_edges, generate, reject_counts
from app.planner.feasibility import aed
from app.planner.gap import Gap
from app.planner.solver import solve_exact
from app.planner.types import Candidate, PlanResult, Snapshot
from app.planner.validate import violations


class StalePlan(Exception):
    """The operation moved on while the plan was being computed."""


class UnsafePlan(Exception):
    """The independent validator rejected the solver's plan."""


@dataclass(frozen=True)
class Planned:
    snapshot: Snapshot
    candidates: list[Candidate]
    result: PlanResult
    # Lots with nowhere to go, and what one person could change about that.
    gaps: dict[str, Gap] = field(default_factory=dict)


def compute(session: Session, operation_id: uuid.UUID) -> Planned:
    op = session.get(Operation, operation_id)
    snapshot = build_snapshot(session, op, active_policy(session, op.id), operation_now(op))
    candidates = generate(snapshot)
    result = solve_exact(snapshot, feasible_edges(candidates))
    problems = violations(snapshot, result.edges)
    if problems:
        raise UnsafePlan("; ".join(problems))
    asked = asks.so_far(session, operation_id)
    gaps = gap_search.find(
        snapshot, candidates, result, already=asked.answered, waiting=asked.waiting, leave=asked.enough
    )
    return Planned(snapshot, candidates, result, gaps)


def _why_not(candidate: Candidate, result: PlanResult) -> str | None:
    """Explain a feasible trip that lost to a better plan."""
    edge = candidate.edge
    if edge is None or edge in result.edges:
        return None
    winner = next((e for e in result.edges if e.lot_id == edge.lot_id), None)
    if winner:
        return (
            f"Possible, but {winner.demand_code} was preferred: {aed(winner.landed_fils)} "
            f"against {aed(edge.landed_fils)}"
        )
    return "Possible alone, but its vehicle, gate, need or budget is used by a better plan"


def apply(ctx: Ctx, planned: Planned, trigger: str) -> PlanRun | None:
    """Record the plan, send its offers and escalate whatever it could not place."""
    if ctx.op.state != OperationState.ACTIVE:
        return None
    snapshot, result = planned.snapshot, planned.result
    if ctx.op.snapshot_version != snapshot.version:
        raise StalePlan(f"planned from {snapshot.version}, now {ctx.op.snapshot_version}")
    s = ctx.session
    trigger_event = ctx.causation_id
    run = PlanRun(
        id=uuid.uuid4(),
        operation_id=ctx.op.id,
        number=s.scalar(select(func.count()).where(PlanRun.operation_id == ctx.op.id)) + 1,
        trigger=trigger,
        trigger_event_id=trigger_event,
        snapshot_version=snapshot.version,
        snapshot_sha256=snapshot.digest(),
        solver=result.solver,
        status=result.status,
        objective=result.objective.as_dict(),
        reject_counts=reject_counts(planned.candidates),
        warnings=list(result.warnings),
        runtime_ms=result.runtime_ms,
        planned_at=snapshot.now,
    )
    s.add(run)
    s.flush()
    for position, c in enumerate(planned.candidates):
        s.add(
            PlanEdge(
                id=uuid.uuid4(),
                plan_run_id=run.id,
                position=position,
                lot_id=uuid.UUID(c.lot_id),
                demand_id=c.demand_id and uuid.UUID(c.demand_id),
                slot_id=c.slot_id and uuid.UUID(c.slot_id),
                feasible=c.feasible,
                selected=c.edge in result.edges if c.edge else False,
                findings=[f.as_dict() for f in c.findings],
                landed_fils=c.edge.landed_fils if c.edge else None,
                mass_g=c.edge.mass_g if c.edge else None,
                slack_minutes=c.edge.slack_minutes if c.edge else None,
                note=_why_not(c, result),
            )
        )
    s.flush()
    trips = ", ".join(f"{e.lot_code} to {e.demand_code}" for e in result.edges) or "nothing it can place"
    ctx.emit(
        "PLAN_COMPUTED", run, f"Plan {run.number} ({trigger}): {trips}",
        status=result.status, mass_g=result.objective.mass_g, cost_fils=result.objective.cost_fils,
    )  # fmt: skip
    planned_event = ctx.causation_id
    for edge in result.edges:
        ctx.causation_id = planned_event
        offer = offers.create_offer(ctx, edge, run)
        cases.settle(ctx, CaseType.NO_FEASIBLE_ALTERNATIVE, offer.lot_id, f"Offer {offer.code} was made")
    ctx.causation_id = planned_event
    _escalate(ctx, planned, asks.pursue(ctx, planned.gaps))
    ctx.bump()
    _coalesce(ctx)
    return run


def _escalate(ctx: Ctx, planned: Planned, asking: set[uuid.UUID]) -> None:
    """Tell a person early about every eligible lot with nowhere to go. Not while a question may still help."""
    lots = ctx.session.scalars(
        select(MaterialLot)
        .where(MaterialLot.operation_id == ctx.op.id, MaterialLot.state == LotState.ELIGIBLE_AVAILABLE)
        .order_by(MaterialLot.code)
    )
    for lot in lots:
        if lot.id in asking:
            cases.settle(
                ctx, CaseType.NO_FEASIBLE_ALTERNATIVE, lot.id, "The agent asks someone for a small change"
            )
            continue
        near = closest(planned.candidates, str(lot.id))
        if near is None:
            why, codes = "nobody here needs this item type", [Reason.TYPE_MISMATCH]
        elif near.feasible:
            why, codes = _why_not(near, planned.result), [Reason.NO_FEASIBLE_ALTERNATIVE]
        else:
            who = f"need {near.demand_code}: " if near.demand_code else ""
            why = who + "; ".join(f.message for f in near.findings)
            codes = [f.code for f in near.findings]
        cases.open_case(
            ctx, CaseType.NO_FEASIBLE_ALTERNATIVE, lot, lot_id=lot.id,
            summary=f"No safe option for lot {lot.code}. Closest: {why}",
            suggestion="Add a matching need or vehicle, or plan another outcome before the deadline",
            reasons=[str(x) for x in codes], due_at=ctx.op.clearance_deadline, urgency="medium",
        )  # fmt: skip


def _coalesce(ctx: Ctx) -> None:
    """This plan already used the latest facts, so older queued plans have nothing to add."""
    ctx.session.execute(
        update(OutboxTask)
        .where(
            OutboxTask.operation_id == ctx.op.id,
            OutboxTask.type == TaskType.REPLAN,
            OutboxTask.state == TaskState.PENDING,
        )
        .values(state=TaskState.DONE, last_error="covered by a newer plan")
    )
