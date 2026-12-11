"""Trips and places."""

from alembic import op

revision = "0013"
down_revision = "0012"


def upgrade() -> None:
    for sql in [
        """CREATE TABLE trips (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            name varchar(100) NOT NULL,
            destination varchar(160) NOT NULL DEFAULT '',
            start_date date,
            end_date date,
            status varchar(16) NOT NULL DEFAULT 'planned',
            notes text NOT NULL DEFAULT '',
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT trips_status_check CHECK (
                status IN ('planned','active','done')))""",
        """CREATE INDEX trips_user_start_idx
        ON trips (user_id, start_date DESC)""",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON trips TO hq_app",
    ]:
        op.execute(sql)


def downgrade() -> None:
    op.drop_table("trips")
