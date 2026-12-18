from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer, model_validator

from app.models.enums import BookingStatus
from app.schemas.booking import BookingEventSummary
from app.schemas.event import _normalize_search_date


def _fmt_money(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}"


class BookingTrendPoint(BaseModel):
    """Daily aggregated booking metrics."""

    date: str
    confirmed_bookings: int
    cancelled_bookings: int
    tickets_booked: int
    revenue: Decimal

    @field_serializer("revenue")
    def _serialize_revenue(self, value: Decimal) -> str:
        return _fmt_money(value)


class TopEventMetric(BaseModel):
    """Per-event booking and seat utilization summary."""

    event_id: UUID
    event_code: str
    name: str
    category: str
    confirmed_tickets: int
    total_seats: int
    available_seats: int
    revenue: Decimal

    @field_serializer("revenue")
    def _serialize_revenue(self, value: Decimal) -> str:
        return _fmt_money(value)


class AdminAnalyticsResponse(BaseModel):
    """Real database-derived dashboard and analytics summary."""

    total_events: int
    upcoming_events: int
    confirmed_bookings: int
    cancelled_bookings: int
    tickets_booked: int
    total_seats: int
    available_seats: int
    confirmed_revenue: Decimal
    booking_trends: list[BookingTrendPoint]
    top_events: list[TopEventMetric]

    @field_serializer("confirmed_revenue")
    def _serialize_total_revenue(self, value: Decimal) -> str:
        return _fmt_money(value)


class AdminAnalyticsQuery(BaseModel):
    """Optional UTC date range for booking trend aggregation."""

    start_date: date | datetime | None = None
    end_date: date | datetime | None = None

    @model_validator(mode="after")
    def _validate_range(self) -> "AdminAnalyticsQuery":
        start_dt = _normalize_search_date(self.start_date, is_end=False)
        end_dt = _normalize_search_date(self.end_date, is_end=True)
        if start_dt is not None and end_dt is not None and start_dt > end_dt:
            raise ValueError("start_date cannot be after end_date.")
        return self

    def normalized_bounds(self) -> tuple[datetime | None, datetime | None]:
        return (
            _normalize_search_date(self.start_date, is_end=False),
            _normalize_search_date(self.end_date, is_end=True),
        )


class AdminBookingCustomerSummary(BaseModel):
    """Minimal customer fields for admin booking management."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    email: str


class AdminBookingResponse(BaseModel):
    """Administrative booking row including customer and event context."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    booking_reference: str
    ticket_quantity: int
    unit_price_snapshot: Decimal = Field(validation_alias="unit_price")
    total_price: Decimal
    status: BookingStatus
    booked_at: datetime
    cancelled_at: datetime | None
    customer: AdminBookingCustomerSummary = Field(validation_alias="user")
    event: BookingEventSummary

    @field_serializer("unit_price_snapshot", "total_price")
    def _serialize_money(self, value: Decimal) -> str:
        return _fmt_money(value)


class AdminBookingsQuery(BaseModel):
    """Query parameters for administrative booking list."""

    status: BookingStatus | None = None
    event_id: UUID | None = None
    search: str | None = Field(default=None, max_length=200)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class AuditLogResponse(BaseModel):
    """Administrative audit trail record."""

    id: UUID
    actor_user_id: UUID | None
    actor_email: str | None = None
    actor_full_name: str | None = None
    action: str
    entity_type: str
    entity_id: UUID | None
    metadata: dict[str, Any]
    created_at: datetime


class AdminActivityQuery(BaseModel):
    """Query parameters for audit log feed."""

    action: str | None = Field(default=None, max_length=100)
    entity_type: str | None = Field(default=None, max_length=100)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=25, ge=1, le=100)
