import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import Decision, HoldState, OfferState, Role
from app.persistence.models.base import Base, InOperation, Versioned, code, one_of, timestamp, uuid_pk

ACTIVE = text("state in ('SOFT_ACTIVE', 'COMMITTED_ACTIVE')")


class Offer(InOperation, Versioned, Base):
    """Exact terms put to a supplier, a recipient and a carrier."""

    __tablename__ = "offer"
    __table_args__ = (
        UniqueConstraint("operation_id", "code"),
        one_of("state", OfferState),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("landed_cost_fils = lot_price_fils + carrier_quote_fils", name="cost_adds_up"),
        CheckConstraint("lot_price_fils >= 0 and carrier_quote_fils >= 0", name="cost_not_negative"),
    )

    id: Mapped[uuid_pk]
    code: Mapped[code]
    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("material_lot.id"), index=True)
    demand_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("demand.id"), index=True)
    slot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("carrier_slot.id"))
    plan_run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("plan_run.id"))
    supersedes_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("offer.id"))
    state: Mapped[str] = mapped_column(default=OfferState.PENDING_ACCEPTANCES)
    attempt: Mapped[int]
    policy_version: Mapped[int]
    terms: Mapped[dict] = mapped_column(JSONB)
    terms_hash: Mapped[str]
    quantity: Mapped[int]
    mass_g: Mapped[int]
    lot_price_fils: Mapped[int]
    carrier_quote_fils: Mapped[int]
    landed_cost_fils: Mapped[int]
    pickup_start: Mapped[timestamp]
    pickup_end: Mapped[timestamp]
    delivery_start: Mapped[timestamp]
    delivery_end: Mapped[timestamp]
    slack_minutes: Mapped[int]
    expires_at: Mapped[timestamp]
    needs_review: Mapped[bool]
    created_at: Mapped[timestamp]
    recorded_at: Mapped[datetime] = mapped_column(server_default=func.now())
    committed_at: Mapped[timestamp | None]
    closed_at: Mapped[timestamp | None]
    close_reason: Mapped[str | None]


class Hold(InOperation, Base):
    """What an offer has taken off the table.

    The database itself refuses a second active hold on a lot, a slot, or a vehicle that is
    already busy at that time, whatever the application does.
    """

    __tablename__ = "hold"
    __table_args__ = (
        one_of("state", HoldState),
        Index("uq_hold_active_lot", "lot_id", unique=True, postgresql_where=ACTIVE),
        Index("uq_hold_active_slot", "slot_id", unique=True, postgresql_where=ACTIVE),
        ExcludeConstraint(
            (text("int4range(vehicle_no, vehicle_no, '[]')"), "&&"),
            (text("tstzrange(block_start, block_end)"), "&&"),
            name="ex_hold_vehicle_time",
            where=ACTIVE,
        ),
        CheckConstraint("quantity > 0 and cost_fils >= 0", name="amounts_valid"),
    )

    id: Mapped[uuid_pk]
    offer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offer.id"), unique=True)
    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("material_lot.id"))
    demand_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("demand.id"))
    slot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("carrier_slot.id"))
    vehicle_no: Mapped[int]
    block_start: Mapped[timestamp]
    block_end: Mapped[timestamp]
    state: Mapped[str] = mapped_column(default=HoldState.SOFT_ACTIVE)
    quantity: Mapped[int]
    cost_fils: Mapped[int]
    created_at: Mapped[timestamp]
    released_at: Mapped[timestamp | None]


class Acceptance(Base):
    """One party's answer to one exact set of terms."""

    __tablename__ = "acceptance"
    __table_args__ = (
        UniqueConstraint("offer_id", "role"),
        one_of("role", Role),
        one_of("decision", Decision),
    )

    id: Mapped[uuid_pk]
    offer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offer.id"), index=True)
    role: Mapped[str]
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id"))
    decision: Mapped[str]
    terms_hash: Mapped[str]
    policy_version: Mapped[int]
    amount_fils: Mapped[int | None]
    reason: Mapped[str | None]
    decided_at: Mapped[timestamp]
