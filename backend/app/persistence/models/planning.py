import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.persistence.models.base import Base, InOperation, timestamp, uuid_pk


class PlanRun(InOperation, Base):
    """One solver run: what triggered it, what it saw and what it chose."""

    __tablename__ = "plan_run"

    id: Mapped[uuid_pk]
    number: Mapped[int]
    trigger: Mapped[str]
    trigger_event_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("domain_event.id"))
    snapshot_version: Mapped[int]
    snapshot_sha256: Mapped[str]
    solver: Mapped[str]
    status: Mapped[str]
    objective: Mapped[dict] = mapped_column(JSONB)
    reject_counts: Mapped[dict] = mapped_column(JSONB)
    warnings: Mapped[list] = mapped_column(JSONB, default=list)
    runtime_ms: Mapped[float]
    planned_at: Mapped[timestamp]
    recorded_at: Mapped[datetime] = mapped_column(server_default=func.now())

    edges: Mapped[list["PlanEdge"]] = relationship(order_by="PlanEdge.position")


class PlanEdge(Base):
    """A candidate trip, kept whether it was chosen, passed over or refused."""

    __tablename__ = "plan_edge"

    id: Mapped[uuid_pk]
    plan_run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("plan_run.id"), index=True)
    position: Mapped[int]
    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("material_lot.id"))
    demand_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("demand.id"))
    slot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("carrier_slot.id"))
    feasible: Mapped[bool]
    selected: Mapped[bool] = mapped_column(default=False)
    findings: Mapped[list] = mapped_column(JSONB, default=list)
    landed_fils: Mapped[int | None]
    mass_g: Mapped[int | None]
    slack_minutes: Mapped[int | None]
    # Why a feasible trip was not chosen.
    note: Mapped[str | None]
