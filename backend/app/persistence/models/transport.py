import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Integer, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.enums import SlotState
from app.persistence.models.base import Base, InOperation, Versioned, code, one_of, timestamp, uuid_pk


class Vehicle(InOperation, Base):
    """A physical vehicle. Several slots can describe one vehicle, so conflicts are checked here."""

    __tablename__ = "vehicle"
    __table_args__ = (UniqueConstraint("operation_id", "code"),)

    id: Mapped[uuid_pk]
    code: Mapped[code]
    carrier_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organization.id"))
    # Used by the exclusion constraint on hold, which needs a range-friendly key.
    resource_no: Mapped[int] = mapped_column(Integer, Identity(), unique=True)


class CarrierSlot(InOperation, Versioned, Base):
    """Transport a carrier says is available. This is not a booking."""

    __tablename__ = "carrier_slot"
    __table_args__ = (
        UniqueConstraint("operation_id", "code"),
        one_of("state", SlotState),
        CheckConstraint("block_end > block_start", name="block_ordered"),
        CheckConstraint("loading_minutes > 0 and unloading_minutes > 0", name="durations_positive"),
        CheckConstraint(
            "max_weight_g > 0 and max_volume_l > 0 and max_length_mm > 0", name="capacity_positive"
        ),
        CheckConstraint("quote_fils >= 0", name="quote_not_negative"),
    )

    id: Mapped[uuid_pk]
    code: Mapped[code]
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicle.id"))
    carrier_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organization.id"))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id"))
    state: Mapped[str] = mapped_column(default=SlotState.DRAFT)
    block_start: Mapped[timestamp]
    block_end: Mapped[timestamp]
    gate_code: Mapped[str]
    destinations: Mapped[list[str]] = mapped_column(JSONB)
    loading_start: Mapped[timestamp]
    loading_minutes: Mapped[int]
    unloading_minutes: Mapped[int]
    max_weight_g: Mapped[int]
    max_volume_l: Mapped[int]
    max_length_mm: Mapped[int]
    quote_fils: Mapped[int]
    quote_expires_at: Mapped[timestamp]
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    confirmed_at: Mapped[timestamp | None]

    vehicle: Mapped[Vehicle] = relationship(lazy="joined")
