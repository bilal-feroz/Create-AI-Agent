from alembic import context

from app.persistence.db import get_engine
from app.persistence.models import Base


def run() -> None:
    with get_engine().connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


run()
