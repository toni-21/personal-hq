"""Rename areas to endeavours."""

from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    for sql in [
        "ALTER TABLE areas RENAME TO endeavours",
        "ALTER INDEX areas_active_name_idx RENAME TO endeavours_active_name_idx",
        "ALTER INDEX areas_user_sort_idx RENAME TO endeavours_user_sort_idx",
        "ALTER TABLE endeavours RENAME CONSTRAINT areas_colour_hex TO endeavours_colour_hex",
    ]:
        op.execute(sql)


def downgrade() -> None:
    for sql in [
        "ALTER TABLE endeavours RENAME CONSTRAINT endeavours_colour_hex TO areas_colour_hex",
        "ALTER INDEX endeavours_user_sort_idx RENAME TO areas_user_sort_idx",
        "ALTER INDEX endeavours_active_name_idx RENAME TO areas_active_name_idx",
        "ALTER TABLE endeavours RENAME TO areas",
    ]:
        op.execute(sql)
