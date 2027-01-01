"""proposal"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "proposal",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("offer_id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("terms_hash", sa.String(), nullable=False),
        sa.Column("changes", postgresql.JSONB(), nullable=False),
        sa.Column("works", sa.Boolean(), nullable=True),
        sa.Column("reader", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "kind in ('ACCEPT', 'DECLINE', 'CANCEL', 'CHANGE')", name=op.f("ck_proposal_kind_known")
        ),
        sa.CheckConstraint("state in ('OPEN', 'CONFIRMED', 'DISMISSED')", name=op.f("ck_proposal_state_known")),
        sa.ForeignKeyConstraint(["message_id"], ["message.id"], name="fk_proposal_message_id"),
        sa.ForeignKeyConstraint(["offer_id"], ["offer.id"], name="fk_proposal_offer_id"),
        sa.ForeignKeyConstraint(["org_id"], ["organization.id"], name="fk_proposal_org_id"),
        sa.ForeignKeyConstraint(["decided_by"], ["app_user.id"], name="fk_proposal_decided_by"),
        sa.ForeignKeyConstraint(["operation_id"], ["operation.id"], name="fk_proposal_operation_id"),
        sa.PrimaryKeyConstraint("id", name="pk_proposal"),
        sa.UniqueConstraint("message_id", name="uq_proposal_message_id"),
    )
    op.create_index("ix_proposal_offer_id", "proposal", ["offer_id"])
    op.create_index("ix_proposal_operation_id", "proposal", ["operation_id"])
    op.add_column(
        "message",
        sa.Column(
            "recorded_at", sa.DateTime(timezone=True), server_default=sa.text("clock_timestamp()"), nullable=False
        ),
    )
    op.add_column("raw_submission", sa.Column("photo_sha256", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("raw_submission", "photo_sha256")
    op.drop_column("message", "recorded_at")
    op.drop_table("proposal")
