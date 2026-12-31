import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import EvidenceStep, Role, ShipmentState
from app.persistence.models.base import Base, InOperation, Versioned, one_of, timestamp, uuid_pk


class Shipment(InOperation, Versioned, Base):
    """Created once when an offer commits. Custody only moves on evidence from two people."""

    __tablename__ = "shipment"
    __table_args__ = (one_of("state", ShipmentState),)

    id: Mapped[uuid_pk]
    offer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offer.id"), unique=True)
    hold_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hold.id"), unique=True)
    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("material_lot.id"), index=True)
    demand_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("demand.id"))
    slot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("carrier_slot.id"))
    state: Mapped[str] = mapped_column(default=ShipmentState.READY_FOR_PICKUP)
    quantity: Mapped[int]
    created_at: Mapped[timestamp]
    picked_up_at: Mapped[timestamp | None]
    delivered_at: Mapped[timestamp | None]
    received_at: Mapped[timestamp | None]
    installed_at: Mapped[timestamp | None]


class Evidence(InOperation, Base):
    """One person's statement about one step. Never edited."""

    __tablename__ = "evidence"
    __table_args__ = (
        UniqueConstraint("shipment_id", "step", "role"),
        one_of("step", EvidenceStep),
        one_of("role", Role),
        CheckConstraint("quantity >= 0", name="quantity_not_negative"),
    )

    id: Mapped[uuid_pk]
    shipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shipment.id"), index=True)
    step: Mapped[str]
    role: Mapped[str]
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id"))
    quantity: Mapped[int]
    condition: Mapped[str | None]
    procurement_reference: Mapped[str | None]
    intended_use: Mapped[str | None]
    note: Mapped[str | None]
    code_sha256: Mapped[str | None]
    attested_at: Mapped[timestamp]
    recorded_at: Mapped[datetime] = mapped_column(server_default=func.now())
