"""ask"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

BEFORE = (
    "REPLAN", "COMMIT_OFFER", "EXPIRE_OFFER", "REMIND_ACCEPTANCES", "PREPARE_PICKUP", "CHECK_PICKUP",
    "CHECK_RECEIPT", "CLOSE_CLEARANCE",
)  # fmt: skip
TASK_TYPE = op.f("ck_outbox_task_type_known")


def _allow(types: tuple[str, ...]) -> None:
    op.drop_constraint(TASK_TYPE, "outbox_task")
    op.create_check_constraint(TASK_TYPE, "outbox_task", f"type in ({', '.join(map(repr, types))})")


def upgrade() -> None:
    op.create_table(
        "ask",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("lot_id", sa.Uuid(), nullable=False),
        sa.Column("demand_id", sa.Uuid(), nullable=False),
        sa.Column("slot_id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("changes", postgresql.JSONB(), nullable=False),
        sa.Column("obstacle", sa.String(), nullable=False),
        sa.Column("question", sa.String(), nullable=False),
        sa.Column("mass_g", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "state in ('OPEN', 'AGREED', 'REFUSED', 'LAPSED', 'WITHDRAWN')", name=op.f("ck_ask_state_known")
        ),
        sa.ForeignKeyConstraint(["lot_id"], ["material_lot.id"], name="fk_ask_lot_id"),
        sa.ForeignKeyConstraint(["demand_id"], ["demand.id"], name="fk_ask_demand_id"),
        sa.ForeignKeyConstraint(["slot_id"], ["carrier_slot.id"], name="fk_ask_slot_id"),
        sa.ForeignKeyConstraint(["org_id"], ["organization.id"], name="fk_ask_org_id"),
        sa.ForeignKeyConstraint(["decided_by"], ["app_user.id"], name="fk_ask_decided_by"),
        sa.ForeignKeyConstraint(["operation_id"], ["operation.id"], name="fk_ask_operation_id"),
        sa.PrimaryKeyConstraint("id", name="pk_ask"),
    )
    op.create_index("ix_ask_operation_id", "ask", ["operation_id"])
    # One question at a time about the same lot.
    op.create_index("uq_ask_open_lot", "ask", ["lot_id"], unique=True, postgresql_where=sa.text("state = 'OPEN'"))
    _allow((*BEFORE, "EXPIRE_ASK"))


def downgrade() -> None:
    op.execute("delete from outbox_task where type = 'EXPIRE_ASK'")
    _allow(BEFORE)
    op.drop_table("ask")
