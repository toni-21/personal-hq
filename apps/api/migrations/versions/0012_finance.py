"""Finance entries, budgets and savings goals."""

from alembic import op

revision = "0012"
down_revision = "0011"


def upgrade() -> None:
    for sql in [
        """CREATE TABLE finance_entries (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            kind varchar(16) NOT NULL,
            amount numeric(12,2) NOT NULL,
            category varchar(60) NOT NULL DEFAULT '',
            note text NOT NULL DEFAULT '',
            occurred_on date NOT NULL DEFAULT current_date,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT finance_entries_kind_check CHECK (
                kind IN ('income','expense','saving')),
            CONSTRAINT finance_entries_amount_check CHECK (amount > 0))""",
        """CREATE INDEX finance_entries_user_date_idx
        ON finance_entries (user_id, occurred_on DESC)""",
        """CREATE TABLE finance_budgets (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            category varchar(60) NOT NULL,
            monthly_limit numeric(12,2) NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT finance_budgets_limit_check CHECK (monthly_limit > 0))""",
        """CREATE UNIQUE INDEX finance_budgets_user_category_idx
        ON finance_budgets (user_id, lower(category))""",
        """CREATE TABLE finance_goals (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            name varchar(80) NOT NULL,
            target_amount numeric(12,2) NOT NULL,
            saved_amount numeric(12,2) NOT NULL DEFAULT 0,
            target_date date,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT finance_goals_amount_check CHECK (
                target_amount > 0 AND saved_amount >= 0))""",
        """CREATE INDEX finance_goals_user_idx ON finance_goals (user_id)""",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON finance_entries, finance_budgets, finance_goals TO hq_app",
    ]:
        op.execute(sql)


def downgrade() -> None:
    for table in ("finance_goals", "finance_entries", "finance_budgets"):
        op.drop_table(table)
