"""Everything one action needs: the locked operation, its policy, the clock and who is acting."""

import uuid
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.domain.enums import ActorKind, OperationState, Role, TaskType
from app.domain.errors import Conflict, Forbidden, NotFound
from app.observability import current_correlation_id
from app.persistence.models import DomainEvent, Membership, Operation, OperationPolicy, OutboxTask, User


@dataclass(frozen=True)
class Actor:
    user_id: uuid.UUID
    org_id: uuid.UUID
    role: Role
    name: str


def operation_now(op: Operation) -> datetime:
    """The only clock that domain rules may use. Client time is never trusted."""
    return op.simulated_now if op.clock_mode == "simulated" else datetime.now(UTC)


@dataclass
class Ctx:
    session: Session
    op: Operation
    policy: OperationPolicy
    now: datetime
    kind: ActorKind
    actor: Actor | None = None
    correlation_id: uuid.UUID = field(default_factory=current_correlation_id)
    causation_id: uuid.UUID | None = None

    def local(self, value: datetime) -> str:
        return value.astimezone(ZoneInfo(self.op.timezone)).strftime("%H:%M")

    def as_agent(self) -> "Ctx":
        """For history lines about what the agent did, inside the request of a person."""
        return replace(self, kind=ActorKind.AGENT, actor=None)

    def require_role(self, *roles: Role) -> Actor:
        if self.actor is None or self.actor.role not in roles:
            raise Forbidden("ROLE_NOT_ALLOWED", f"Only {' or '.join(roles)} can do this")
        return self.actor

    def require_active(self) -> None:
        if self.op.state != OperationState.ACTIVE:
            raise Conflict("OPERATION_NOT_ACTIVE", f"The operation is {self.op.state}", state=self.op.state)

    def bump(self) -> None:
        """Mark every plan made before this point as stale."""
        self.op.snapshot_version += 1

    def emit(
        self,
        type_: str,
        entity,
        summary: str,
        *,
        lot_id: uuid.UUID | None = None,
        reason: str | None = None,
        **data,
    ) -> DomainEvent:
        """Append to the history. Later events in the same action point back at this one."""
        self.op.event_seq += 1
        event = DomainEvent(
            id=uuid.uuid4(),
            operation_id=self.op.id,
            seq=self.op.event_seq,
            type=type_,
            actor_kind=self.kind,
            actor_id=self.actor.user_id if self.actor else None,
            entity_type=entity.__tablename__,
            entity_id=entity.id,
            lot_id=lot_id,
            correlation_id=self.correlation_id,
            causation_id=self.causation_id,
            reason=reason,
            summary=summary,
            data=data,
            occurred_at=self.now,
        )
        self.session.add(event)
        self.session.flush()
        self.causation_id = event.id
        return event

    def enqueue(
        self,
        type_: TaskType,
        dedupe_key: str,
        *,
        due_at: datetime | None = None,
        entity_id: uuid.UUID | None = None,
        priority: int = 5,
        **payload,
    ) -> None:
        """Queue work in this transaction. The same key is only ever queued once."""
        self.session.execute(
            insert(OutboxTask)
            .values(
                id=uuid.uuid4(),
                operation_id=self.op.id,
                type=type_,
                entity_id=entity_id,
                payload=payload,
                dedupe_key=f"{self.op.id}:{dedupe_key}",
                priority=priority,
                state="PENDING",
                due_at=due_at or self.now,
                attempts=0,
                max_attempts=5,
                causation_id=self.causation_id,
            )
            .on_conflict_do_nothing(index_elements=["dedupe_key"])
        )

    def request_replan(self, trigger: str, *, urgent: bool = False) -> None:
        self.bump()
        if self.op.state == OperationState.ACTIVE:
            self.enqueue(
                TaskType.REPLAN,
                f"replan:{self.op.snapshot_version}",
                priority=1 if urgent else 4,
                trigger=trigger,
            )


def active_policy(session: Session, operation_id: uuid.UUID) -> OperationPolicy:
    return session.scalars(
        select(OperationPolicy).where(OperationPolicy.operation_id == operation_id, OperationPolicy.active)
    ).one()


def lock_operation(
    session: Session,
    operation_id: uuid.UUID,
    *,
    kind: ActorKind,
    actor: Actor | None = None,
    causation_id: uuid.UUID | None = None,
) -> Ctx:
    """Every write starts here, so writes to one operation happen one at a time."""
    op = session.scalars(
        select(Operation)
        .where(Operation.id == operation_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one_or_none()
    if op is None:
        raise NotFound("OPERATION_NOT_FOUND", "No such operation")
    return Ctx(
        session=session,
        op=op,
        policy=active_policy(session, operation_id),
        now=operation_now(op),
        kind=kind,
        actor=actor,
        causation_id=causation_id,
    )


def actor_in(session: Session, user: User, operation_id: uuid.UUID) -> Actor:
    """The caller's role in this operation. Outsiders are told it does not exist."""
    member = session.scalars(
        select(Membership).where(Membership.operation_id == operation_id, Membership.user_id == user.id)
    ).one_or_none()
    if member is None:
        raise NotFound("OPERATION_NOT_FOUND", "No such operation")
    return Actor(user.id, user.organization_id, Role(member.role), user.display_name)
