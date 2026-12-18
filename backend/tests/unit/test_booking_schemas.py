from typing import Any

import pytest
from app.schemas.booking import BookEventRequest
from pydantic import ValidationError


@pytest.mark.unit
def test_book_event_request_accepts_positive_integers() -> None:
    single = BookEventRequest.model_validate({"tickets": 1, "seat_numbers": [1]})
    multi = BookEventRequest.model_validate({"tickets": 4, "seat_numbers": [1, 2, 3, 4]})
    assert single.tickets == 1
    assert multi.tickets == 4


@pytest.mark.unit
@pytest.mark.parametrize(
    "invalid_tickets",
    [0, -1, -5, 1.5, 2.0, True, False, "2", None],
)
def test_book_event_request_rejects_invalid_quantities(invalid_tickets: Any) -> None:
    with pytest.raises(ValidationError):
        BookEventRequest.model_validate({"tickets": invalid_tickets})
