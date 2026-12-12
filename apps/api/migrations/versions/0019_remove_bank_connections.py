"""Remove Enable Banking connections and account mapping fields."""

from alembic import op

revision = "0019"
down_revision = "0018"


def upgrade() -> None:
    for sql in [
        "DROP INDEX IF EXISTS finance_accounts_provider_hash_idx",
        "ALTER TABLE finance_accounts DROP COLUMN IF EXISTS provider_account_hash",
        "ALTER TABLE finance_accounts DROP COLUMN IF EXISTS connection_id",
        "DROP TABLE IF EXISTS finance_connections",
        "UPDATE finance_transactions SET source = 'csv' WHERE source = 'enable_banking'",
        "ALTER TABLE finance_transactions DROP CONSTRAINT IF EXISTS finance_transactions_source_check",
        """ALTER TABLE finance_transactions ADD CONSTRAINT finance_transactions_source_check
            CHECK (source IN ('csv','manual'))""",
    ]:
        op.execute(sql)


def downgrade() -> None:
    # The bank-connection feature was removed intentionally. Restore the
    # previous schema from a backup if it is ever needed again.
    pass
