"""Reports, research jobs and automation failures."""

from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade() -> None:
    for sql in [
        """CREATE TABLE reports (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            kind varchar(16) NOT NULL,
            title varchar(200) NOT NULL,
            body text NOT NULL DEFAULT '',
            summary text NOT NULL DEFAULT '',
            sources jsonb NOT NULL DEFAULT '[]'::jsonb,
            period_start date,
            period_end date,
            cost_usd numeric(12,6) NOT NULL DEFAULT 0,
            prompt_tokens integer NOT NULL DEFAULT 0,
            completion_tokens integer NOT NULL DEFAULT 0,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT reports_kind_check CHECK (
                kind IN ('daily','weekly','research')))""",
        "CREATE INDEX reports_user_created_idx ON reports (user_id, created_at DESC)",
        """CREATE TABLE research_jobs (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            query text NOT NULL,
            status varchar(16) NOT NULL DEFAULT 'queued',
            report_id uuid REFERENCES reports(id) ON DELETE SET NULL,
            error text NOT NULL DEFAULT '',
            cost_usd numeric(12,6) NOT NULL DEFAULT 0,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT research_jobs_status_check CHECK (
                status IN ('queued','running','done','failed')))""",
        """CREATE INDEX research_jobs_user_created_idx
        ON research_jobs (user_id, created_at DESC)""",
        "CREATE INDEX research_jobs_status_idx ON research_jobs (status)",
        """CREATE TABLE automation_failures (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            workflow varchar(80) NOT NULL,
            message text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            resolved_at timestamptz)""",
        """CREATE INDEX automation_failures_user_created_idx
        ON automation_failures (user_id, created_at DESC)""",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON reports, research_jobs, automation_failures TO hq_app",
    ]:
        op.execute(sql)


def downgrade() -> None:
    for table in ("automation_failures", "research_jobs", "reports"):
        op.drop_table(table)
