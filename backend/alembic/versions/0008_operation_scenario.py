"""operation scenario"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("operation", sa.Column("scenario", sa.String(), nullable=True))
    # Every synthetic operation so far is a copy of the exhibition hall.
    op.execute("update operation set scenario = 'hall' where synthetic")


def downgrade() -> None:
    op.drop_column("operation", "scenario")
