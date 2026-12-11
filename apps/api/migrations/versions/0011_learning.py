"""Learning topics and resources."""

from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade() -> None:
    for sql in [
        """CREATE TABLE learning_topics (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            name varchar(80) NOT NULL,
            description text NOT NULL DEFAULT '',
            status varchar(16) NOT NULL DEFAULT 'active',
            target_date date,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT learning_topics_status_check CHECK (
                status IN ('active','paused','done')))""",
        """CREATE INDEX learning_topics_user_idx
        ON learning_topics (user_id, status, lower(name))""",
        """CREATE TABLE learning_resources (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            topic_id uuid NOT NULL
                REFERENCES learning_topics(id) ON DELETE CASCADE,
            title varchar(200) NOT NULL,
            url varchar(500) NOT NULL DEFAULT '',
            kind varchar(16) NOT NULL DEFAULT 'article',
            status varchar(16) NOT NULL DEFAULT 'todo',
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT learning_resources_kind_check CHECK (
                kind IN ('book','course','article','video','other')),
            CONSTRAINT learning_resources_status_check CHECK (
                status IN ('todo','doing','done')))""",
        """CREATE INDEX learning_resources_topic_idx
        ON learning_resources (user_id, topic_id)""",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON learning_topics, learning_resources TO hq_app",
    ]:
        op.execute(sql)


def downgrade() -> None:
    for table in ("learning_resources", "learning_topics"):
        op.drop_table(table)
