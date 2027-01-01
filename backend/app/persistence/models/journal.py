import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import ActorKind, CaseState, CaseType, TaskState, TaskType
from app.persistence.models.base import Base, InOperation, Versioned, one_of, timestamp, uuid_pk


class DomainEvent(InOperation, Base):
    """Append-only history. A trigger in the migration refuses updates and deletes."""

    __tablename__ = "domain_event"
    __table_args__ = (UniqueConstraint("operation_id", "seq"), one_of("actor_kind", ActorKind))

    id: Mapped[uuid_pk]
    seq: Mapped[int]
    type: Mapped[str]
    actor_kind: Mapped[str]
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    entity_type: Mapped[str]
    entity_id: Mapped[uuid.UUID]
    lot_id: Mapped[uuid.UUID | None]
    correlation_id: Mapped[uuid.UUID]
    causation_id: Mapped[uuid.UUID | None]
    reason: Mapped[str | None]
    summary: Mapped[str]
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    occurred_at: Mapped[timestamp]
    recorded_at: Mapped[datetime] = mapped_column(server_default=func.now())


class OutboxTask(InOperation, Base):
    """Work the agent still has to do. Written in the same transaction as the change behind it."""

    __tablename__ = "outbox_task"
    __table_args__ = (
        one_of("type", TaskType),
        one_of("state", TaskState),
        Index("ix_outbox_due", "state", "due_at"),
    )

    id: Mapped[uuid_pk]
    type: Mapped[str]
    entity_id: Mapped[uuid.UUID | None]
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    dedupe_key: Mapped[str] = mapped_column(unique=True)
    priority: Mapped[int] = mapped_column(default=5)
    state: Mapped[str] = mapped_column(default=TaskState.PENDING)
    # Measured on the operation clock.
    due_at: Mapped[timestamp]
    # Measured on the wall clock, for retries and crashed workers.
    not_before: Mapped[timestamp | None]
    lease_owner: Mapped[str | None]
    lease_until: Mapped[timestamp | None]
    attempts: Mapped[int] = mapped_column(default=0)
    max_attempts: Mapped[int] = mapped_column(default=5)
    last_error: Mapped[str | None]
    causation_id: Mapped[uuid.UUID | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[timestamp | None]


class Message(InOperation, Base):
    """An in-app message. Delivery outside the app is never implied."""

    __tablename__ = "message"
    __table_args__ = (
        CheckConstraint("status in ('SENT_IN_APP', 'ACKNOWLEDGED', 'FAILED', 'UNKNOWN')", name="status_known"),
    )

    id: Mapped[uuid_pk]
    sender_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    target_org_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organization.id"), index=True)
    offer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("offer.id"))
    reply_to_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("message.id"))
    template: Mapped[str]
    body: Mapped[str]
    status: Mapped[str] = mapped_column(default="SENT_IN_APP")
    classification: Mapped[str | None]
    created_at: Mapped[timestamp]
    acknowledged_at: Mapped[timestamp | None]


class ExceptionCase(InOperation, Versioned, Base):
    """Something a person has to look at."""

    __tablename__ = "exception_case"
    __table_args__ = (
        one_of("type", CaseType),
        one_of("state", CaseState),
        Index(
            "uq_case_open", "operation_id", "type", "entity_id", unique=True,
            postgresql_where=text("state = 'OPEN'"),
        ),
    )  # fmt: skip

    id: Mapped[uuid_pk]
    type: Mapped[str]
    urgency: Mapped[str]
    entity_type: Mapped[str]
    entity_id: Mapped[uuid.UUID]
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("material_lot.id"))
    reasons: Mapped[list] = mapped_column(JSONB, default=list)
    summary: Mapped[str]
    suggestion: Mapped[str]
    assigned_role: Mapped[str]
    due_at: Mapped[timestamp | None]
    state: Mapped[str] = mapped_column(default=CaseState.OPEN)
    opened_at: Mapped[timestamp]
    resolved_at: Mapped[timestamp | None]
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    resolution: Mapped[str | None]


class IdempotencyRecord(InOperation, Base):
    """The stored answer to a write, returned again when the same request is repeated."""

    __tablename__ = "idempotency_record"
    __table_args__ = (UniqueConstraint("operation_id", "actor_id", "route", "key"),)

    id: Mapped[uuid_pk]
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id"))
    route: Mapped[str]
    key: Mapped[str]
    request_sha256: Mapped[str]
    response: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ModelCall(Base):
    """One paid reading. It holds no text and no person, so it stays when a demo copy is deleted."""

    __tablename__ = "model_call"
    __table_args__ = (CheckConstraint("outcome in ('STARTED', 'READ', 'FAILED')", name="outcome_known"),)

    id: Mapped[uuid_pk]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
    kind: Mapped[str]
    model: Mapped[str]
    outcome: Mapped[str]
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    duration_ms: Mapped[int] = mapped_column(default=0)


class WorkerHeartbeat(Base):
    __tablename__ = "worker_heartbeat"

    worker: Mapped[str] = mapped_column(primary_key=True)
    seen_at: Mapped[timestamp]
    tasks_done: Mapped[int] = mapped_column(default=0)
    tasks_failed: Mapped[int] = mapped_column(default=0)
