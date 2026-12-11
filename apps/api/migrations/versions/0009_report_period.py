"""One daily or weekly report per period."""

from alembic import op

revision = "0009"
down_revision = "0008"


def upgrade() -> None:
    op.execute(
        """CREATE UNIQUE INDEX reports_period_key
        ON reports (user_id, kind, period_start)
        WHERE period_start IS NOT NULL"""
    )


def downgrade() -> None:
    op.execute("DROP INDEX reports_period_key")
