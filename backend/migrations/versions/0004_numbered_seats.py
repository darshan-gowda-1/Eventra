"""Preserve historic quantity-only tickets with empty seat assignments."""

import sqlalchemy as sa
from alembic import op

revision = "0004_numbered_seats"
down_revision = "0003_add_perf_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "bookings", sa.Column("seat_numbers", sa.JSON(), nullable=False, server_default="[]")
    )


def downgrade() -> None:
    op.drop_column("bookings", "seat_numbers")
