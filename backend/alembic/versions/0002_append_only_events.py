"""append only events"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# Demo reset has to clear its own synthetic operation, so it opts out for one transaction.
FUNCTION = """
create function refuse_history_change() returns trigger language plpgsql as $$
begin
  if current_setting('aftershow.demo_reset', true) = 'on' then
    return coalesce(new, old);
  end if;
  raise exception '% is append-only', tg_table_name;
end $$
"""
TABLES = ("domain_event", "evidence", "acceptance")


def upgrade() -> None:
    op.execute(FUNCTION)
    for table in TABLES:
        op.execute(
            f"create trigger {table}_append_only before update or delete on {table} "
            "for each row execute function refuse_history_change()"
        )


def downgrade() -> None:
    for table in TABLES:
        op.execute(f"drop trigger {table}_append_only on {table}")
    op.execute("drop function refuse_history_change()")
