"""Remove the learning and research domains."""

from alembic import op

revision = "0014"
down_revision = "0013"


def upgrade() -> None:
    for sql in [
        "DELETE FROM reports WHERE kind = 'research'",
        "DROP TABLE IF EXISTS research_jobs",
        "DROP TABLE IF EXISTS learning_resources",
        "DROP TABLE IF EXISTS learning_topics",
        "ALTER TABLE reports DROP CONSTRAINT IF EXISTS reports_kind_check",
        "ALTER TABLE reports ADD CONSTRAINT reports_kind_check CHECK (kind IN ('daily','weekly'))",
    ]:
        op.execute(sql)


def downgrade() -> None:
    # Recreate empty shells so earlier migrations can still drop them.
    for table in ("research_jobs", "learning_topics", "learning_resources"):
        op.execute(f"CREATE TABLE IF NOT EXISTS {table} (id uuid PRIMARY KEY)")
