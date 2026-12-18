from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, Numeric, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.database import Base
from app.utils.clock import utc_now

if TYPE_CHECKING:
    from app.models.booking import Booking


class Event(Base):
    """Ticketed event entity with capacity and pricing invariants."""

    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint(
            "event_code = UPPER(TRIM(event_code)) AND LENGTH(TRIM(event_code)) > 0",
            name="event_code_normalized",
        ),
        CheckConstraint("end_datetime > start_datetime", name="end_after_start"),
        CheckConstraint("ticket_price >= 0", name="ticket_price_nonnegative"),
        CheckConstraint("total_seats >= 1", name="total_seats_positive"),
        CheckConstraint("available_seats >= 0", name="available_seats_nonnegative"),
        CheckConstraint("total_seats >= available_seats", name="total_gte_available_seats"),
        Index("ix_events_start_datetime", "start_datetime"),
        Index("ix_events_category_start_datetime", "category", "start_datetime"),
        Index("ix_events_ticket_price", "ticket_price"),
        Index("ix_events_venue", "venue"),
        Index("ix_events_name", "name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    venue: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    start_datetime: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_datetime: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ticket_price: Mapped[Decimal] = mapped_column(
        Numeric(precision=10, scale=2, asdecimal=True),
        nullable=False,
    )
    total_seats: Mapped[int] = mapped_column(Integer, nullable=False)
    available_seats: Mapped[int] = mapped_column(Integer, nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )

    bookings: Mapped[list[Booking]] = relationship(
        "Booking",
        back_populates="event",
        passive_deletes=True,
    )

    @validates("event_code")
    def _normalize_event_code(self, _key: str, value: str) -> str:
        return value.strip().upper()
