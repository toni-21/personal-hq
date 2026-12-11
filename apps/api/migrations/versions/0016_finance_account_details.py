"""Add UK account identity fields without storing the full account number."""

from alembic import op

revision = "0016"
down_revision = "0015"


def upgrade() -> None:
    for sql in [
        "ALTER TABLE finance_accounts ADD COLUMN holder_name varchar(120) NOT NULL DEFAULT ''",
        "ALTER TABLE finance_accounts ADD COLUMN sort_code varchar(8) NOT NULL DEFAULT ''",
        "ALTER TABLE finance_accounts ADD COLUMN account_last4 varchar(4) NOT NULL DEFAULT ''",
        "ALTER TABLE finance_accounts ADD COLUMN iban_last4 varchar(4) NOT NULL DEFAULT ''",
    ]:
        op.execute(sql)


def downgrade() -> None:
    for column in ("iban_last4", "account_last4", "sort_code", "holder_name"):
        op.execute(f"ALTER TABLE finance_accounts DROP COLUMN {column}")
