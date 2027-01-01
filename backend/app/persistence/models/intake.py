import uuid

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import DemandState, LotState
from app.persistence.models.base import Base, InOperation, Versioned, code, one_of, timestamp, uuid_pk


class RawSubmission(InOperation, Base):
    """Exactly what someone wrote, and what was read from it."""

    __tablename__ = "raw_submission"
    __table_args__ = (CheckConstraint("kind in ('lot', 'demand')", name="kind_known"),)

    id: Mapped[uuid_pk]
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id"))
    kind: Mapped[str]
    language: Mapped[str]
    text: Mapped[str]
    sha256: Mapped[str]
    # Set when the facts were read from a photo. The photo itself is not kept.
    photo_sha256: Mapped[str | None]
    parser: Mapped[str]
    parse_status: Mapped[str]
    # field -> {value, span, start, end, status}
    fields: Mapped[dict] = mapped_column(JSONB, default=dict)
    questions: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[timestamp]

    @property
    def from_photo(self) -> bool:
        return self.photo_sha256 is not None


class MaterialLot(InOperation, Versioned, Base):
    """One whole lot. Unknown facts stay null; they are never defaulted."""

    __tablename__ = "material_lot"
    __table_args__ = (
        UniqueConstraint("operation_id", "code"),
        one_of("state", LotState),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_mass_g > 0", name="mass_positive"),
        CheckConstraint("length_mm > 0 and width_mm > 0 and height_mm > 0", name="dimensions_positive"),
        CheckConstraint("packed_volume_l > 0 and max_packed_length_mm > 0", name="packing_positive"),
        CheckConstraint("asking_price_fils >= 0", name="price_not_negative"),
        CheckConstraint("available_until > ready_from", name="window_ordered"),
    )

    id: Mapped[uuid_pk]
    code: Mapped[code]
    title: Mapped[str]
    supplier_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organization.id"))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id"))
    submission_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_submission.id"))
    state: Mapped[str] = mapped_column(default=LotState.DRAFT)

    category: Mapped[str | None]
    material: Mapped[str | None]
    quantity: Mapped[int | None]
    unit_mass_g: Mapped[int | None]
    length_mm: Mapped[int | None]
    width_mm: Mapped[int | None]
    height_mm: Mapped[int | None]
    packed_volume_l: Mapped[int | None]
    max_packed_length_mm: Mapped[int | None]
    condition: Mapped[str | None]
    gate_code: Mapped[str] = mapped_column(default="G1")
    ready_from: Mapped[timestamp | None]
    available_until: Mapped[timestamp | None]
    asking_price_fils: Mapped[int | None]
    branding: Mapped[str | None]
    powered: Mapped[bool] = mapped_column(default=False)
    release_confirmed: Mapped[bool] = mapped_column(default=False)
    nonstructural_attested: Mapped[bool] = mapped_column(default=False)
    nonhazardous_attested: Mapped[bool] = mapped_column(default=False)
    brand_release_confirmed: Mapped[bool] = mapped_column(default=False)

    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    confirmed_at: Mapped[timestamp | None]
    offer_attempts: Mapped[int] = mapped_column(default=0)
    block_reasons: Mapped[list] = mapped_column(JSONB, default=list)
    disposition: Mapped[str | None]


class Demand(InOperation, Versioned, Base):
    """A confirmed purchasing need. Reserved and fulfilled counts can never exceed it."""

    __tablename__ = "demand"
    __table_args__ = (
        UniqueConstraint("operation_id", "code"),
        one_of("state", DemandState),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("reserved_quantity >= 0 and fulfilled_quantity >= 0", name="counts_not_negative"),
        CheckConstraint("reserved_quantity + fulfilled_quantity <= quantity", name="not_over_allocated"),
        CheckConstraint("max_landed_cost_fils >= 0", name="cap_not_negative"),
        CheckConstraint("receive_until > receive_from", name="window_ordered"),
    )

    id: Mapped[uuid_pk]
    code: Mapped[code]
    title: Mapped[str]
    recipient_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organization.id"))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id"))
    submission_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_submission.id"))
    state: Mapped[str] = mapped_column(default=DemandState.DRAFT)

    category: Mapped[str | None]
    materials: Mapped[list[str]] = mapped_column(JSONB, default=list)
    quantity: Mapped[int | None]
    reserved_quantity: Mapped[int] = mapped_column(default=0)
    fulfilled_quantity: Mapped[int] = mapped_column(default=0)
    length_mm: Mapped[int | None]
    width_mm: Mapped[int | None]
    height_mm: Mapped[int | None]
    tol_length_mm: Mapped[int | None]
    tol_width_mm: Mapped[int | None]
    tol_height_mm: Mapped[int | None]
    conditions: Mapped[list[str]] = mapped_column(JSONB, default=list)
    location: Mapped[str | None]
    receive_from: Mapped[timestamp | None]
    receive_until: Mapped[timestamp | None]
    max_landed_cost_fils: Mapped[int | None]
    procurement_reference: Mapped[str | None]
    handling_confirmed: Mapped[bool] = mapped_column(default=False)

    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    confirmed_at: Mapped[timestamp | None]
    cancel_reason: Mapped[str | None]
