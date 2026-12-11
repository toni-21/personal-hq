"""Scoped AI access: an audit log and the single focus row."""

from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade() -> None:
    for sql in [
        """CREATE TABLE ai_audit (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            tool varchar(64) NOT NULL,
            node_type varchar(16),
            node_id uuid,
            request jsonb NOT NULL DEFAULT '{}'::jsonb,
            result_summary text NOT NULL DEFAULT '',
            success boolean NOT NULL DEFAULT true,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ai_audit_node_type_check CHECK (
                node_type IS NULL OR node_type IN ('endeavour','item')))""",
        """CREATE INDEX ai_audit_user_created_idx
        ON ai_audit (user_id, created_at DESC)""",
        """CREATE TABLE ai_focus (
            id integer PRIMARY KEY CHECK (id = 1),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            node_type varchar(16) NOT NULL,
            node_id uuid NOT NULL,
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ai_focus_node_type_check CHECK (
                node_type IN ('endeavour','item')))""",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON ai_audit, ai_focus TO hq_app",
    ]:
        op.execute(sql)


def downgrade() -> None:
    for table in ("ai_focus", "ai_audit"):
        op.drop_table(table)
