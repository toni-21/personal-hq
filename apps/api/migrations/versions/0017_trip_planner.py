"""Add trip kind, travellers, visa state, documents and itinerary."""

from alembic import op

revision = "0017"
down_revision = "0016"


def upgrade() -> None:
    for sql in [
        "ALTER TABLE trips ADD COLUMN kind varchar(16) NOT NULL DEFAULT 'trip'",
        "ALTER TABLE trips ADD COLUMN travelers varchar(160) NOT NULL DEFAULT ''",
        "ALTER TABLE trips ADD COLUMN visa_status varchar(16) NOT NULL DEFAULT 'not_needed'",
        "ALTER TABLE trips ADD COLUMN documents jsonb NOT NULL DEFAULT '[]'::jsonb",
        "ALTER TABLE trips ADD COLUMN itinerary jsonb NOT NULL DEFAULT '[]'::jsonb",
        """ALTER TABLE trips ADD CONSTRAINT trips_kind_check
            CHECK (kind IN ('trip','social'))""",
        """ALTER TABLE trips ADD CONSTRAINT trips_visa_check
            CHECK (visa_status IN ('not_needed','not_started','submitted','approved'))""",
    ]:
        op.execute(sql)


def downgrade() -> None:
    for sql in (
        "ALTER TABLE trips DROP CONSTRAINT trips_visa_check",
        "ALTER TABLE trips DROP CONSTRAINT trips_kind_check",
        "ALTER TABLE trips DROP COLUMN itinerary",
        "ALTER TABLE trips DROP COLUMN documents",
        "ALTER TABLE trips DROP COLUMN visa_status",
        "ALTER TABLE trips DROP COLUMN travelers",
        "ALTER TABLE trips DROP COLUMN kind",
    ):
        op.execute(sql)
