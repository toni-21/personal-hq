"""Add the typed work tree, links and commitment check-ins."""

from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    for sql in [
        "ALTER TABLE endeavours ADD COLUMN parent_id uuid REFERENCES endeavours(id)",
        "ALTER TABLE endeavours ADD COLUMN kind varchar(16) NOT NULL DEFAULT 'endeavour'",
        "ALTER TABLE endeavours ADD COLUMN status varchar(16) NOT NULL DEFAULT 'active'",
        "ALTER TABLE endeavours ADD COLUMN priority smallint NOT NULL DEFAULT 0",
        "ALTER TABLE endeavours ADD COLUMN due_at timestamptz",
        "ALTER TABLE endeavours ADD COLUMN target_at timestamptz",
        "ALTER TABLE endeavours ADD COLUMN times_per_week smallint",
        "ALTER TABLE endeavours ADD COLUMN completed_at timestamptz",
        "ALTER TABLE endeavours ALTER COLUMN colour SET DEFAULT '#5ab9fc'",
        (
            "ALTER TABLE endeavours ADD CONSTRAINT endeavours_kind_check "
            "CHECK (kind IN ('endeavour','goal','project','milestone','task','commitment'))"
        ),
        (
            "ALTER TABLE endeavours ADD CONSTRAINT endeavours_status_check "
            "CHECK (status IN ('active','paused','done'))"
        ),
        (
            "ALTER TABLE endeavours ADD CONSTRAINT endeavours_priority_check "
            "CHECK (priority BETWEEN 0 AND 3)"
        ),
        (
            "ALTER TABLE endeavours ADD CONSTRAINT endeavours_weekly_check "
            "CHECK (times_per_week IS NULL OR times_per_week BETWEEN 1 AND 7)"
        ),
        (
            "ALTER TABLE endeavours ADD CONSTRAINT endeavours_parent_check "
            "CHECK (parent_id IS NULL OR parent_id <> id)"
        ),
        "DROP INDEX endeavours_active_name_idx",
        (
            "CREATE UNIQUE INDEX endeavours_active_sibling_name_idx ON endeavours ("
            "user_id, COALESCE(parent_id, '00000000-0000-0000-0000-000000000000'::uuid), "
            "lower(name)) WHERE archived_at IS NULL"
        ),
        (
            "CREATE INDEX endeavours_parent_sort_idx ON endeavours ("
            "user_id, parent_id, sort_order, lower(name))"
        ),
        """CREATE TABLE endeavour_links (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            from_id uuid NOT NULL REFERENCES endeavours(id) ON DELETE CASCADE,
            to_id uuid NOT NULL REFERENCES endeavours(id) ON DELETE CASCADE,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT endeavour_links_order_check CHECK (from_id < to_id),
            CONSTRAINT endeavour_links_pair_key UNIQUE (from_id, to_id))""",
        "CREATE INDEX endeavour_links_user_idx ON endeavour_links (user_id, from_id)",
        """CREATE TABLE commitment_checkins (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            endeavour_id uuid NOT NULL REFERENCES endeavours(id) ON DELETE CASCADE,
            completed_on date NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT commitment_checkins_day_key UNIQUE (endeavour_id, completed_on))""",
        (
            "CREATE INDEX commitment_checkins_user_date_idx "
            "ON commitment_checkins (user_id, completed_on)"
        ),
        "GRANT SELECT, INSERT, UPDATE, DELETE ON endeavour_links TO hq_app",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON commitment_checkins TO hq_app",
    ]:
        op.execute(sql)


def downgrade() -> None:
    for sql in [
        "DROP TABLE commitment_checkins",
        "DROP TABLE endeavour_links",
        "DROP INDEX endeavours_parent_sort_idx",
        "DROP INDEX endeavours_active_sibling_name_idx",
        (
            "CREATE UNIQUE INDEX endeavours_active_name_idx ON endeavours (user_id, lower(name)) "
            "WHERE archived_at IS NULL"
        ),
        "ALTER TABLE endeavours DROP CONSTRAINT endeavours_parent_check",
        "ALTER TABLE endeavours DROP CONSTRAINT endeavours_weekly_check",
        "ALTER TABLE endeavours DROP CONSTRAINT endeavours_priority_check",
        "ALTER TABLE endeavours DROP CONSTRAINT endeavours_status_check",
        "ALTER TABLE endeavours DROP CONSTRAINT endeavours_kind_check",
        "ALTER TABLE endeavours DROP COLUMN completed_at",
        "ALTER TABLE endeavours DROP COLUMN times_per_week",
        "ALTER TABLE endeavours DROP COLUMN target_at",
        "ALTER TABLE endeavours DROP COLUMN due_at",
        "ALTER TABLE endeavours DROP COLUMN priority",
        "ALTER TABLE endeavours DROP COLUMN status",
        "ALTER TABLE endeavours DROP COLUMN kind",
        "ALTER TABLE endeavours DROP COLUMN parent_id",
        "ALTER TABLE endeavours ALTER COLUMN colour SET DEFAULT '#c5b6ff'",
    ]:
        op.execute(sql)
