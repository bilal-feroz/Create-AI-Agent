import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import OperationState
from app.persistence.models.base import Base, InOperation, Versioned, code, one_of, timestamp, uuid_pk


class Operation(Versioned, Base):
    __tablename__ = "operation"
    __table_args__ = (
        one_of("state", OperationState),
        CheckConstraint("clock_mode in ('simulated', 'real')", name="clock_mode_known"),
        CheckConstraint("clock_mode = 'real' or simulated_now is not null", name="simulated_has_time"),
        CheckConstraint("clearance_deadline > starts_at", name="deadline_after_start"),
    )

    id: Mapped[uuid_pk]
    label: Mapped[str]
    # Which demo scenario this copy plays. Empty for a real operation.
    scenario: Mapped[str | None]
    synthetic: Mapped[bool]
    timezone: Mapped[str] = mapped_column(default="Asia/Dubai")
    state: Mapped[str] = mapped_column(default=OperationState.DRAFT)
    starts_at: Mapped[timestamp]
    clearance_deadline: Mapped[timestamp]
    clock_mode: Mapped[str]
    simulated_now: Mapped[timestamp | None]
    # Changes whenever a fact the planner reads changes. A plan made from an older one is discarded.
    snapshot_version: Mapped[int] = mapped_column(default=1)
    event_seq: Mapped[int] = mapped_column(default=0)
    escalation_contact: Mapped[str] = mapped_column(default="coordinator")
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"))


class OperationPolicy(InOperation, Base):
    """Versioned limits. Rows are never edited, only replaced."""

    __tablename__ = "operation_policy"
    __table_args__ = (
        UniqueConstraint("operation_id", "version"),
        Index("uq_policy_active", "operation_id", unique=True, postgresql_where=text("active")),
        CheckConstraint(
            "operation_budget_fils >= 0 and auto_authority_fils >= 0 and transaction_cap_fils >= 0 "
            "and cancellation_fee_fils >= 0",
            name="money_not_negative",
        ),
    )

    id: Mapped[uuid_pk]
    version: Mapped[int]
    active: Mapped[bool] = mapped_column(default=True)
    allowed_categories: Mapped[list[str]] = mapped_column(JSONB)
    clearance_buffer_minutes: Mapped[int]
    offer_ttl_minutes: Mapped[int]
    min_notice_minutes: Mapped[int]
    min_decision_minutes: Mapped[int]
    max_offer_attempts: Mapped[int]
    operation_budget_fils: Mapped[int]
    auto_authority_fils: Mapped[int]
    transaction_cap_fils: Mapped[int]
    cancellation_fee_fils: Mapped[int] = mapped_column(default=0)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))


class Gate(InOperation, Base):
    __tablename__ = "gate"
    __table_args__ = (
        UniqueConstraint("operation_id", "code"),
        CheckConstraint("closes_at > opens_at and capacity > 0", name="usable"),
    )

    id: Mapped[uuid_pk]
    code: Mapped[code]
    opens_at: Mapped[timestamp]
    closes_at: Mapped[timestamp]
    capacity: Mapped[int]


class RouteAssumption(InOperation, Base):
    """A stated travel time with its source. Never presented as live routing."""

    __tablename__ = "route_assumption"
    __table_args__ = (
        UniqueConstraint("operation_id", "gate_code", "destination"),
        CheckConstraint("travel_minutes > 0", name="travel_positive"),
    )

    id: Mapped[uuid_pk]
    gate_code: Mapped[code]
    destination: Mapped[str]
    travel_minutes: Mapped[int]
    source: Mapped[str]
    recorded_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
