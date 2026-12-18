from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response, status

from app.dependencies.auth import get_current_user
from app.dependencies.services import get_booking_service
from app.models.user import User
from app.schemas.booking import BookEventRequest, BookingResponse, MyBookingsQuery
from app.schemas.common import PaginatedResponse
from app.services.booking_service import BookingService

router = APIRouter(tags=["Bookings"])


@router.get("/events/{event_id}/seats")
def seat_map(
    event_id: UUID,
    response: Response,
    current_user: User = Depends(get_current_user),
    booking_service: BookingService = Depends(get_booking_service),
) -> dict[str, int | list[int] | str]:
    response.headers["Cache-Control"] = "private, no-store"
    return booking_service.seat_map(event_id)


@router.post(
    "/events/{event_id}/book",
    response_model=BookingResponse,
    status_code=status.HTTP_201_CREATED,
)
def book_event(
    event_id: UUID,
    payload: BookEventRequest,
    response: Response,
    idempotency_key: str | None = Header(
        default=None,
        alias="Idempotency-Key",
        min_length=8,
        max_length=128,
    ),
    current_user: User = Depends(get_current_user),
    booking_service: BookingService = Depends(get_booking_service),
) -> BookingResponse:
    """Book one or more tickets for an upcoming event atomically."""
    booking, is_replay = booking_service.book_event(
        event_id=event_id,
        tickets=payload.tickets,
        seat_numbers=payload.seat_numbers,
        actor=current_user,
        idempotency_key=idempotency_key,
    )
    if is_replay:
        response.status_code = status.HTTP_200_OK
        response.headers["X-Idempotent-Replay"] = "true"
    return BookingResponse.model_validate(booking)


@router.post(
    "/bookings/{booking_id}/cancel",
    response_model=BookingResponse,
    status_code=status.HTTP_200_OK,
)
def cancel_booking(
    booking_id: UUID,
    current_user: User = Depends(get_current_user),
    booking_service: BookingService = Depends(get_booking_service),
) -> BookingResponse:
    """Cancel the authenticated user's booking before event start and restore seats."""
    booking = booking_service.cancel_booking(booking_id=booking_id, actor=current_user)
    return BookingResponse.model_validate(booking)


@router.get(
    "/bookings/me",
    response_model=PaginatedResponse[BookingResponse],
    status_code=status.HTTP_200_OK,
)
def get_my_bookings(
    query: MyBookingsQuery = Query(),
    current_user: User = Depends(get_current_user),
    booking_service: BookingService = Depends(get_booking_service),
) -> PaginatedResponse[BookingResponse]:
    """List paginated bookings belonging exclusively to the authenticated user."""
    items, total = booking_service.list_my_bookings(
        actor=current_user,
        status=query.status,
        period=query.period,
        page=query.page,
        page_size=query.page_size,
    )
    return PaginatedResponse[BookingResponse](
        items=[BookingResponse.model_validate(item) for item in items],
        total=total,
        page=query.page,
        page_size=query.page_size,
    )
