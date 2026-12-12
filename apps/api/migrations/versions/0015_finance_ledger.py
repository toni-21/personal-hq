"""Bank-ready finance ledger, accounts and monthly budget periods."""

from alembic import op

revision = "0015"
down_revision = "0014"


def upgrade() -> None:
    for sql in [
        """CREATE TABLE finance_connections (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            bank_name varchar(80) NOT NULL DEFAULT '',
            environment varchar(16) NOT NULL DEFAULT 'sandbox',
            status varchar(16) NOT NULL DEFAULT 'pending',
            session_ref text NOT NULL DEFAULT '',
            expires_at timestamptz,
            state_hash text,
            state_expires_at timestamptz,
            consumed_at timestamptz,
            last_sync_at timestamptz,
            last_success_at timestamptz,
            last_error text NOT NULL DEFAULT '',
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT finance_connections_environment_check
                CHECK (environment IN ('sandbox','production')),
            CONSTRAINT finance_connections_status_check
                CHECK (status IN ('pending','active','expired','disconnected','error')))""",
        """CREATE INDEX finance_connections_user_status_idx
        ON finance_connections (user_id, status)""",
        """CREATE UNIQUE INDEX finance_connections_state_idx
        ON finance_connections (state_hash)""",
        """CREATE TABLE finance_accounts (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            connection_id uuid REFERENCES finance_connections(id),
            bank_name varchar(80) NOT NULL DEFAULT '',
            nickname varchar(80) NOT NULL DEFAULT '',
            masked_id varchar(80) NOT NULL DEFAULT '',
            currency varchar(3) NOT NULL DEFAULT 'GBP',
            kind varchar(16) NOT NULL DEFAULT 'current',
            active boolean NOT NULL DEFAULT true,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT finance_accounts_kind_check
                CHECK (kind IN ('current','savings','credit')))""",
        """CREATE INDEX finance_accounts_user_active_idx
        ON finance_accounts (user_id, active)""",
        """CREATE TABLE finance_transactions (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            account_id uuid NOT NULL
                REFERENCES finance_accounts(id) ON DELETE CASCADE,
            provider_id varchar(200) NOT NULL,
            kind varchar(16) NOT NULL DEFAULT 'purchase',
            status varchar(16) NOT NULL DEFAULT 'booked',
            booked_on date,
            value_on date NOT NULL,
            amount_minor bigint NOT NULL,
            currency varchar(3) NOT NULL DEFAULT 'GBP',
            gbp_minor bigint NOT NULL,
            fx_rate numeric(18,8),
            merchant varchar(200) NOT NULL DEFAULT '',
            reference varchar(200) NOT NULL DEFAULT '',
            category varchar(60) NOT NULL DEFAULT '',
            note text NOT NULL DEFAULT '',
            excluded boolean NOT NULL DEFAULT false,
            excluded_reason varchar(200) NOT NULL DEFAULT '',
            review_state varchar(16) NOT NULL DEFAULT 'new',
            source varchar(16) NOT NULL DEFAULT 'enable_banking',
            first_seen_at timestamptz NOT NULL DEFAULT now(),
            last_seen_at timestamptz NOT NULL DEFAULT now(),
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT finance_transactions_kind_check
                CHECK (kind IN ('purchase','refund','income','saving','fee','transfer')),
            CONSTRAINT finance_transactions_status_check
                CHECK (status IN ('pending','booked')),
            CONSTRAINT finance_transactions_source_check
                CHECK (source IN ('enable_banking','csv','manual')),
            CONSTRAINT finance_transactions_review_check
                CHECK (review_state IN ('new','categorised','excluded','review')),
            CONSTRAINT finance_transactions_amount_check CHECK (amount_minor > 0),
            CONSTRAINT finance_transactions_provider_key
                UNIQUE (user_id, account_id, provider_id))""",
        """CREATE INDEX finance_transactions_account_date_idx
        ON finance_transactions (user_id, account_id, value_on DESC)""",
        """CREATE INDEX finance_transactions_category_date_idx
        ON finance_transactions (user_id, lower(category), value_on DESC)""",
        """CREATE INDEX finance_transactions_status_date_idx
        ON finance_transactions (user_id, status, value_on DESC)""",
        """CREATE TABLE finance_balances (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            account_id uuid NOT NULL
                REFERENCES finance_accounts(id) ON DELETE CASCADE,
            type varchar(24) NOT NULL,
            amount_minor bigint NOT NULL,
            currency varchar(3) NOT NULL DEFAULT 'GBP',
            as_of timestamptz,
            fetched_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT finance_balances_type_check
                CHECK (type IN ('booked','available','expected')))""",
        """CREATE INDEX finance_balances_account_idx
        ON finance_balances (user_id, account_id, fetched_at DESC)""",
        """CREATE TABLE finance_budget_periods (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            category varchar(60) NOT NULL,
            month date NOT NULL,
            allocation_minor bigint NOT NULL,
            carry_minor bigint NOT NULL DEFAULT 0,
            closed_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT finance_budget_periods_allocation_check
                CHECK (allocation_minor >= 0),
            CONSTRAINT finance_budget_periods_key
                UNIQUE (user_id, category, month))""",
        """CREATE INDEX finance_budget_periods_month_idx
        ON finance_budget_periods (user_id, month)""",
        """CREATE TABLE finance_sync_jobs (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            account_id uuid REFERENCES finance_accounts(id) ON DELETE SET NULL,
            status varchar(16) NOT NULL DEFAULT 'running',
            started_at timestamptz NOT NULL DEFAULT now(),
            finished_at timestamptz,
            imported_count integer NOT NULL DEFAULT 0,
            updated_count integer NOT NULL DEFAULT 0,
            skipped_count integer NOT NULL DEFAULT 0,
            error text NOT NULL DEFAULT '',
            CONSTRAINT finance_sync_jobs_status_check
                CHECK (status IN ('running','success','partial','failed')))""",
        """CREATE INDEX finance_sync_jobs_user_started_idx
        ON finance_sync_jobs (user_id, started_at DESC)""",
        """GRANT SELECT, INSERT, UPDATE, DELETE ON
            finance_connections, finance_accounts, finance_transactions,
            finance_balances, finance_budget_periods, finance_sync_jobs
        TO hq_app""",
    ]:
        op.execute(sql)


def downgrade() -> None:
    for table in (
        "finance_sync_jobs",
        "finance_budget_periods",
        "finance_balances",
        "finance_transactions",
        "finance_accounts",
        "finance_connections",
    ):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
