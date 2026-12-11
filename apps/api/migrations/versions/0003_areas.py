"""Owner areas that group projects, goals and notes."""

from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    for sql in [
        """CREATE TABLE areas (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            name varchar(80) NOT NULL,
            description text NOT NULL DEFAULT '',
            colour varchar(7) NOT NULL DEFAULT '#c5b6ff',
            sort_order integer NOT NULL DEFAULT 0,
            archived_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT areas_colour_hex CHECK (colour ~ '^#[0-9a-fA-F]{6}$'))""",
        """CREATE UNIQUE INDEX areas_active_name_idx
            ON areas(user_id, lower(name)) WHERE archived_at IS NULL""",
        "CREATE INDEX areas_user_sort_idx ON areas(user_id, sort_order, lower(name))",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON areas TO hq_app",
    ]:
        op.execute(sql)


def downgrade() -> None:
    op.drop_table("areas")
