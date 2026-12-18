"""Add analytics date-range and audit action performance indexes.

Revision ID: 0003_add_perf_indexes
Revises: 0002_add_booking_idempotency_key
Create Date: 2026-12-11 19:50:00
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_add_perf_indexes"
down_revision: str | Sequence[str] | None = "0002_add_booking_idempotency_key"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create indexes supporting Admin Studio date-range analytics and audit filters."""
    op.create_index("ix_bookings_booked_at", "bookings", ["booked_at"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])


def downgrade() -> None:
    """Drop analytics and audit filter indexes."""
    op.drop_index("ix_audit_logs_action", table_name="audit_logs")
    op.drop_index("ix_bookings_booked_at", table_name="bookings")
