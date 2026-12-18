from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from app.schemas.event import (
    AddSeatsRequest,
    EventCreateRequest,
    EventSearchQuery,
    EventUpdateRequest,
)
from pydantic import ValidationError


@pytest.mark.unit
def test_event_create_normalizes_code_and_quantizes_price() -> None:
    start = datetime.now(UTC) + timedelta(days=5)
    req = EventCreateRequest(
        event_code="  craft-2026 ",
        name="  Craft Summit  ",
        description="Deep dive",
        venue="  Bengaluru  ",
        category="  Technology  ",
        start_datetime=start,
        end_datetime=start + timedelta(hours=4),
        ticket_price=Decimal("49.9"),
        total_seats=100,
    )
    assert req.event_code == "CRAFT-2026"
    assert req.name == "Craft Summit"
    assert req.venue == "Bengaluru"
    assert req.category == "Technology"
    assert req.ticket_price == Decimal("49.90")


@pytest.mark.unit
def test_event_create_rejects_naive_timestamps_and_invalid_price_or_capacity() -> None:
    naive = datetime(2027, 1, 10, 9, 0, 0)
    with pytest.raises(ValidationError):
        EventCreateRequest(
            event_code="EVT-1",
            name="Event",
            venue="Venue",
            category="Tech",
            start_datetime=naive,
            end_datetime=naive + timedelta(hours=2),
            ticket_price=Decimal("10.00"),
            total_seats=10,
        )

    aware = datetime.now(UTC) + timedelta(days=2)
    with pytest.raises(ValidationError):
        EventCreateRequest(
            event_code="EVT-2",
            name="Event",
            venue="Venue",
            category="Tech",
            start_datetime=aware,
            end_datetime=aware + timedelta(hours=2),
            ticket_price=Decimal("-0.01"),
            total_seats=10,
        )

    with pytest.raises(ValidationError):
        EventCreateRequest(
            event_code="EVT-3",
            name="Event",
            venue="Venue",
            category="Tech",
            start_datetime=aware,
            end_datetime=aware + timedelta(hours=2),
            ticket_price=Decimal("10.00"),
            total_seats=0,
        )


@pytest.mark.unit
def test_event_search_validates_bounds_and_page_size() -> None:
    with pytest.raises(ValidationError):
        EventSearchQuery(min_price=Decimal("50.00"), max_price=Decimal("10.00"))

    with pytest.raises(ValidationError):
        EventSearchQuery(
            start_date=datetime(2027, 2, 10, tzinfo=UTC),
            end_date=datetime(2027, 2, 1, tzinfo=UTC),
        )

    with pytest.raises(ValidationError):
        EventSearchQuery(page_size=101)

    date_only = EventSearchQuery.model_validate(
        {"start_date": "2027-02-01", "end_date": "2027-02-05"}
    ).to_params()
    assert date_only.start_date == datetime(2027, 2, 1, 0, 0, 0, tzinfo=UTC)
    assert date_only.end_date == datetime(2027, 2, 5, 23, 59, 59, 999999, tzinfo=UTC)


@pytest.mark.unit
def test_add_seats_and_update_validation() -> None:
    with pytest.raises(ValidationError):
        AddSeatsRequest(additional_seats=0)

    upd = EventUpdateRequest(name="  Updated Name  ")
    dumped = upd.model_dump(exclude_unset=True)
    assert dumped == {"name": "Updated Name"}
