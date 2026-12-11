"""Protect migration metadata."""

from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.execute("REVOKE ALL ON public.alembic_version FROM hq_app")


def downgrade() -> None:
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON public.alembic_version TO hq_app"
    )
