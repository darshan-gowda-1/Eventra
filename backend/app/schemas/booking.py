from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    computed_field,
    field_serializer,
    field_validator,
    model_validator,
)

from app.models.enums import BookingStatus
from app.utils.clock import utc_now


class BookEventRequest(BaseModel):
    """Booking creation payload enforcing strict integer ticket quantities."""

    model_config = ConfigDict(extra="forbid")

    tickets: StrictInt = Field(ge=1, le=100)
    seat_numbers: list[StrictInt] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_selection(self) -> "BookEventRequest":
        if (
            len(self.seat_numbers) != self.tickets
            or min(self.seat_numbers) < 1
            or len(set(self.seat_numbers)) != self.tickets
        ):
            raise ValueError("Select a distinct numbered seat for each ticket.")
        return self

    @field_validator("tickets", mode="before")
    @classmethod
    def _reject_non_integers(cls, value: Any) -> Any:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("Ticket quantity must be a positive integer.")
        return value


class BookingEventSummary(BaseModel):
    """Embedded event details returned with a booking record."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    event_code: str
    name: str
    venue: str
    category: str
    start_datetime: datetime
    end_datetime: datetime


class BookingResponse(BaseModel):
    """Booking representation including historical price snapshots."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    booking_reference: str
    user_id: UUID
    event_id: UUID
    ticket_quantity: int
    seat_numbers: list[int] = Field(default_factory=list)

    @field_validator("seat_numbers", mode="before")
    @classmethod
    def legacy_seats(cls, value: Any) -> Any:
        return [] if value is None else value

    unit_price_snapshot: Decimal = Field(validation_alias="unit_price")
    total_price: Decimal
    status: BookingStatus
    booked_at: datetime
    cancelled_at: datetime | None
    event: BookingEventSummary

    @field_serializer("unit_price_snapshot", "total_price")
    def _serialize_money(self, value: Decimal) -> str:
        return f"{value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def can_cancel(self) -> bool:
        """Return True only for confirmed bookings whose event has not started."""
        if self.status != BookingStatus.CONFIRMED:
            return False
        start = self.event.start_datetime
        if start.tzinfo is None:
            start = start.replace(tzinfo=UTC)
        return start > utc_now()


class MyBookingsQuery(BaseModel):
    """Validated query parameters for user booking history."""

    status: BookingStatus | None = None
    period: Literal["upcoming", "past", "cancelled"] | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=12, ge=1, le=100)
