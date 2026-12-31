"""plan edge note"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("plan_edge", sa.Column("note", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("plan_edge", "note")
