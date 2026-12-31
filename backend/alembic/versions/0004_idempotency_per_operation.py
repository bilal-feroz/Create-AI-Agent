"""idempotency per operation"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

OLD = "uq_idempotency_record_actor_id_route_key"
NEW = "uq_idempotency_record_operation_id_actor_id_route_key"


def upgrade() -> None:
    # Stored answers are only a retry aid, so old ones can go.
    op.execute("delete from idempotency_record")
    op.add_column("idempotency_record", sa.Column("operation_id", sa.Uuid(), nullable=False))
    op.create_foreign_key(
        "fk_idempotency_record_operation_id", "idempotency_record", "operation", ["operation_id"], ["id"]
    )
    op.create_index("ix_idempotency_record_operation_id", "idempotency_record", ["operation_id"])
    op.drop_constraint(OLD, "idempotency_record")
    op.create_unique_constraint(NEW, "idempotency_record", ["operation_id", "actor_id", "route", "key"])


def downgrade() -> None:
    op.execute("delete from idempotency_record")
    op.drop_constraint(NEW, "idempotency_record")
    op.create_unique_constraint(OLD, "idempotency_record", ["actor_id", "route", "key"])
    op.drop_index("ix_idempotency_record_operation_id", "idempotency_record")
    op.drop_constraint("fk_idempotency_record_operation_id", "idempotency_record")
    op.drop_column("idempotency_record", "operation_id")
