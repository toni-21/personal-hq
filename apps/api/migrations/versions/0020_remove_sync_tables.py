"""Remove balance snapshots and sync-job tables from the bank adapter."""

from alembic import op

revision = "0020"
down_revision = "0019"


def upgrade() -> None:
    for table in ("finance_sync_jobs", "finance_balances"):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")


def downgrade() -> None:
    # Removed with the bank adapter; restore from backup if needed.
    pass
