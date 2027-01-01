import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import (
    ActorKind,
    AskState,
    CaseState,
    CaseType,
    ProposalKind,
    ProposalState,
    TaskState,
    TaskType,
)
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
    # Scenario time stands still between steps, so the real time keeps a conversation in order.
    recorded_at: Mapped[timestamp] = mapped_column(server_default=text("clock_timestamp()"))
    acknowledged_at: Mapped[timestamp | None]


class Proposal(InOperation, Base):
    """What the agent understood from a reply. Nothing happens until the writer confirms it."""

    __tablename__ = "proposal"
    __table_args__ = (one_of("kind", ProposalKind), one_of("state", ProposalState))

    id: Mapped[uuid_pk]
    # The agent's answer that shows it.
    message_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("message.id"), unique=True)
    offer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offer.id"), index=True)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organization.id"))
    role: Mapped[str]
    kind: Mapped[str]
    state: Mapped[str] = mapped_column(default=ProposalState.OPEN)
    terms_hash: Mapped[str]
    # [{field, value, before, after, quote}]
    changes: Mapped[list] = mapped_column(JSONB, default=list)
    # Whether a trip was found for the change when it was tried out. Null when nothing was tried.
    works: Mapped[bool | None]
    reader: Mapped[str]
    created_at: Mapped[timestamp]
    decided_at: Mapped[timestamp | None]
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))


class Ask(InOperation, Base):
    """The agent asks one person for one small change, because without it a lot has nowhere to go."""

    __tablename__ = "ask"
    __table_args__ = (
        one_of("state", AskState),
        Index("uq_ask_open_lot", "lot_id", unique=True, postgresql_where=text("state = 'OPEN'")),
    )

    id: Mapped[uuid_pk]
    code: Mapped[str]
    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("material_lot.id"))
    # The trip that a yes would open.
    demand_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("demand.id"))
    slot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("carrier_slot.id"))
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organization.id"))
    role: Mapped[str]
    state: Mapped[str] = mapped_column(default=AskState.OPEN)
    # [{field, label, before, after, value}]
    changes: Mapped[list] = mapped_column(JSONB, default=list)
    obstacle: Mapped[str]
    question: Mapped[str]
    mass_g: Mapped[int]
    expires_at: Mapped[timestamp]
    created_at: Mapped[timestamp]
    decided_at: Mapped[timestamp | None]
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))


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
