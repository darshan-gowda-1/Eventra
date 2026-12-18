from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.dependencies.auth import get_current_user, require_admin
from app.dependencies.services import get_event_service
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.event import (
    AddSeatsRequest,
    EventCreateRequest,
    EventResponse,
    EventSearchQuery,
    EventUpdateRequest,
)
from app.services.event_service import EventService

router = APIRouter(prefix="/events", tags=["Events"])


@router.post(
    "",
    response_model=EventResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_event(
    payload: EventCreateRequest,
    admin: User = Depends(require_admin),
    event_service: EventService = Depends(get_event_service),
) -> EventResponse:
    """Create a new upcoming event (Admin only)."""
    event = event_service.create_event(payload=payload, actor=admin)
    return EventResponse.model_validate(event)


@router.get(
    "",
    response_model=PaginatedResponse[EventResponse],
    status_code=status.HTTP_200_OK,
)
def list_events(
    query: EventSearchQuery = Query(),
    current_user: User = Depends(get_current_user),
    event_service: EventService = Depends(get_event_service),
) -> PaginatedResponse[EventResponse]:
    """List upcoming events (authenticated users)."""
    items, total = event_service.search_events(params=query.to_params(), actor=current_user)
    return PaginatedResponse[EventResponse](
        items=[EventResponse.model_validate(item) for item in items],
        total=total,
        page=query.page,
        page_size=query.page_size,
    )


@router.get(
    "/search",
    response_model=PaginatedResponse[EventResponse],
    status_code=status.HTTP_200_OK,
)
def search_events(
    query: EventSearchQuery = Query(),
    current_user: User = Depends(get_current_user),
    event_service: EventService = Depends(get_event_service),
) -> PaginatedResponse[EventResponse]:
    """Search upcoming events by name, venue, category, date range, and price range."""
    items, total = event_service.search_events(params=query.to_params(), actor=current_user)
    return PaginatedResponse[EventResponse](
        items=[EventResponse.model_validate(item) for item in items],
        total=total,
        page=query.page,
        page_size=query.page_size,
    )


@router.get(
    "/{event_id}",
    response_model=EventResponse,
    status_code=status.HTTP_200_OK,
)
def get_event(
    event_id: UUID,
    _current_user: User = Depends(get_current_user),
    event_service: EventService = Depends(get_event_service),
) -> EventResponse:
    """Get details for a single event by UUID."""
    event = event_service.get_event(event_id)
    return EventResponse.model_validate(event)


@router.put(
    "/{event_id}",
    response_model=EventResponse,
    status_code=status.HTTP_200_OK,
)
def update_event(
    event_id: UUID,
    payload: EventUpdateRequest,
    admin: User = Depends(require_admin),
    event_service: EventService = Depends(get_event_service),
) -> EventResponse:
    """Update event metadata, pricing, dates, or capacity (Admin only)."""
    event = event_service.update_event(event_id=event_id, payload=payload, actor=admin)
    return EventResponse.model_validate(event)


@router.delete(
    "/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_event(
    event_id: UUID,
    admin: User = Depends(require_admin),
    event_service: EventService = Depends(get_event_service),
) -> None:
    """Safely delete an unbooked event (Admin only)."""
    event_service.delete_event(event_id=event_id, actor=admin)


@router.post(
    "/{event_id}/add-seats",
    response_model=EventResponse,
    status_code=status.HTTP_200_OK,
)
def add_seats(
    event_id: UUID,
    payload: AddSeatsRequest,
    admin: User = Depends(require_admin),
    event_service: EventService = Depends(get_event_service),
) -> EventResponse:
    """Add positive seat capacity to an event (Admin only)."""
    event = event_service.add_seats(
        event_id=event_id,
        additional_seats=payload.additional_seats,
        actor=admin,
    )
    return EventResponse.model_validate(event)
