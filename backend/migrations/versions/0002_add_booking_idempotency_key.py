"""Add scoped idempotency_key to bookings.

Revision ID: 0002_add_booking_idempotency_key
Revises: 0001_initial_schema
Create Date: 2026-12-11 16:15:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_add_booking_idempotency_key"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add nullable idempotency_key column and scoped partial unique index."""
    op.add_column("bookings", sa.Column("idempotency_key", sa.String(length=128), nullable=True))
    op.create_index(
        "uq_bookings_user_event_idempotency",
        "bookings",
        ["user_id", "event_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )


def downgrade() -> None:
    """Remove idempotency_key partial unique index and column."""
    op.drop_index(
        "uq_bookings_user_event_idempotency",
        table_name="bookings",
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.drop_column("bookings", "idempotency_key")
