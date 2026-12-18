import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal
from urllib.parse import urlparse
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    field_serializer,
    field_validator,
    model_validator,
)

from app.utils.clock import utc_now

_EVENT_CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9_-]*$")


def _ensure_utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Datetime must include a timezone offset (UTC preferred).")
    return value.astimezone(UTC)


def _quantize_money(value: Decimal) -> Decimal:
    quantized = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if value != quantized and value.as_tuple().exponent < -2:  # type: ignore[operator]
        raise ValueError("Monetary values cannot have more than 2 decimal places.")
    return quantized


def _normalize_image_url_value(value: str | None) -> str | None:
    if value is None:
        return None
    trimmed = value.strip()
    if not trimmed:
        return None
    if trimmed.startswith("/") and not trimmed.startswith("//"):
        return trimmed
    parsed = urlparse(trimmed)
    if parsed.scheme.lower() in {"http", "https"} and parsed.netloc:
        return trimmed
    raise ValueError("image_url must be a valid http://, https://, or root-relative URL.")


def _normalize_search_date(value: date | datetime | None, *, is_end: bool) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return _ensure_utc_datetime(value)
    boundary = time(23, 59, 59, 999999, tzinfo=UTC) if is_end else time(0, 0, 0, tzinfo=UTC)
    return datetime.combine(value, boundary)


class EventCreateRequest(BaseModel):
    """Admin payload for creating a new event."""

    model_config = ConfigDict(extra="forbid")

    event_code: str = Field(min_length=2, max_length=50)
    name: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=5000)
    venue: str = Field(min_length=2, max_length=200)
    category: str = Field(min_length=2, max_length=100)
    start_datetime: datetime
    end_datetime: datetime
    ticket_price: Decimal = Field(ge=Decimal("0.00"))
    total_seats: int = Field(ge=1, le=1_000_000)
    image_url: str | None = Field(default=None, max_length=500)

    @field_validator("event_code")
    @classmethod
    def _normalize_code(cls, value: str) -> str:
        normalized = value.strip().upper()
        if len(normalized) < 2 or not _EVENT_CODE_RE.match(normalized):
            raise ValueError(
                "Event code must be 2-50 alphanumeric characters, hyphens, or underscores."
            )
        return normalized

    @field_validator("name", "venue", "category")
    @classmethod
    def _normalize_required_text(cls, value: str) -> str:
        trimmed = value.strip()
        if len(trimmed) < 2:
            raise ValueError("Field must contain at least 2 non-whitespace characters.")
        return trimmed

    @field_validator("description")
    @classmethod
    def _normalize_description(cls, value: str) -> str:
        return value.strip()

    @field_validator("image_url")
    @classmethod
    def _normalize_image_url(cls, value: str | None) -> str | None:
        return _normalize_image_url_value(value)

    @field_validator("start_datetime", "end_datetime")
    @classmethod
    def _validate_tz_aware(cls, value: datetime) -> datetime:
        return _ensure_utc_datetime(value)

    @field_validator("ticket_price")
    @classmethod
    def _validate_price(cls, value: Decimal) -> Decimal:
        return _quantize_money(value)

    @model_validator(mode="after")
    def _validate_date_order(self) -> "EventCreateRequest":
        if self.end_datetime <= self.start_datetime:
            raise ValueError("end_datetime must be strictly after start_datetime.")
        return self


class EventUpdateRequest(BaseModel):
    """Admin payload for updating an event without overwriting omitted fields."""

    model_config = ConfigDict(extra="forbid")

    event_code: str | None = Field(default=None, min_length=2, max_length=50)
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    venue: str | None = Field(default=None, min_length=2, max_length=200)
    category: str | None = Field(default=None, min_length=2, max_length=100)
    start_datetime: datetime | None = None
    end_datetime: datetime | None = None
    ticket_price: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    total_seats: int | None = Field(default=None, ge=1, le=1_000_000)
    image_url: str | None = Field(default=None, max_length=500)

    @field_validator("event_code")
    @classmethod
    def _normalize_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if len(normalized) < 2 or not _EVENT_CODE_RE.match(normalized):
            raise ValueError(
                "Event code must be 2-50 alphanumeric characters, hyphens, or underscores."
            )
        return normalized

    @field_validator("name", "venue", "category")
    @classmethod
    def _normalize_required_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if len(trimmed) < 2:
            raise ValueError("Field must contain at least 2 non-whitespace characters.")
        return trimmed

    @field_validator("description")
    @classmethod
    def _normalize_description(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @field_validator("image_url")
    @classmethod
    def _normalize_image_url(cls, value: str | None) -> str | None:
        return _normalize_image_url_value(value)

    @field_validator("start_datetime", "end_datetime")
    @classmethod
    def _validate_tz_aware(cls, value: datetime | None) -> datetime | None:
        return _ensure_utc_datetime(value) if value is not None else None

    @field_validator("ticket_price")
    @classmethod
    def _validate_price(cls, value: Decimal | None) -> Decimal | None:
        return _quantize_money(value) if value is not None else None


class AddSeatsRequest(BaseModel):
    """Admin payload for adding additional seat capacity to an event."""

    model_config = ConfigDict(extra="forbid")

    additional_seats: int = Field(ge=1, le=1_000_000)


class EventSearchQuery(BaseModel):
    """Validated query parameters for event listing and search."""

    name: str | None = Field(default=None, max_length=200)
    venue: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    start_date: date | datetime | None = None
    end_date: date | datetime | None = None
    min_price: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    max_price: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    include_past: bool = False
    sort_by: Literal["start_datetime", "ticket_price", "created_at", "name"] = "start_datetime"
    sort_order: Literal["asc", "desc"] = "asc"
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=12, ge=1, le=100)

    @model_validator(mode="after")
    def _validate_ranges(self) -> "EventSearchQuery":
        start_dt = _normalize_search_date(self.start_date, is_end=False)
        end_dt = _normalize_search_date(self.end_date, is_end=True)
        if start_dt is not None and end_dt is not None and start_dt > end_dt:
            raise ValueError("start_date cannot be after end_date.")
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.min_price > self.max_price
        ):
            raise ValueError("min_price cannot exceed max_price.")
        return self

    def to_params(self) -> "EventSearchParams":
        return EventSearchParams(
            name=self.name.strip() if self.name and self.name.strip() else None,
            venue=self.venue.strip() if self.venue and self.venue.strip() else None,
            category=self.category.strip() if self.category and self.category.strip() else None,
            start_date=_normalize_search_date(self.start_date, is_end=False),
            end_date=_normalize_search_date(self.end_date, is_end=True),
            min_price=self.min_price,
            max_price=self.max_price,
            include_past=self.include_past,
            sort_by=self.sort_by,
            sort_order=self.sort_order,
            page=self.page,
            page_size=self.page_size,
        )


@dataclass(frozen=True)
class EventSearchParams:
    """Normalized internal search filter specification."""

    name: str | None = None
    venue: str | None = None
    category: str | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    include_past: bool = False
    sort_by: Literal["start_datetime", "ticket_price", "created_at", "name"] = "start_datetime"
    sort_order: Literal["asc", "desc"] = "asc"
    page: int = 1
    page_size: int = 12


class EventResponse(BaseModel):
    """Public/authenticated event representation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    event_code: str
    name: str
    description: str
    venue: str
    category: str
    start_datetime: datetime
    end_datetime: datetime
    ticket_price: Decimal
    total_seats: int
    available_seats: int
    image_url: str | None
    created_at: datetime
    updated_at: datetime

    @field_serializer("ticket_price")
    def _serialize_ticket_price(self, value: Decimal) -> str:
        return f"{value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_sold_out(self) -> bool:
        """Return True when no seats remain available."""
        return self.available_seats <= 0

    @computed_field  # type: ignore[prop-decorator]
    @property
    def has_started(self) -> bool:
        """Return True once the event start time has been reached."""
        start = self.start_datetime
        if start.tzinfo is None:
            start = start.replace(tzinfo=UTC)
        return start <= utc_now()
