"""Map Enable Banking accounts across consent sessions."""

from alembic import op

revision = "0018"
down_revision = "0017"


def upgrade() -> None:
    for sql in [
        "ALTER TABLE finance_connections ADD COLUMN country varchar(2) NOT NULL DEFAULT ''",
        "ALTER TABLE finance_accounts ADD COLUMN provider_account_hash varchar(200)",
        """CREATE UNIQUE INDEX finance_accounts_provider_hash_idx
            ON finance_accounts (user_id, provider_account_hash)""",
    ]:
        op.execute(sql)


def downgrade() -> None:
    for sql in (
        "DROP INDEX IF EXISTS finance_accounts_provider_hash_idx",
        "ALTER TABLE finance_accounts DROP COLUMN IF EXISTS provider_account_hash",
    ):
        op.execute(sql)
    op.execute(
        """DO $$ BEGIN
            ALTER TABLE finance_connections DROP COLUMN IF EXISTS country;
        EXCEPTION WHEN undefined_table THEN NULL;
        END $$"""
    )
