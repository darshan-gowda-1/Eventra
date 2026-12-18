from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError

from app.core.logging import get_logger
from app.exceptions.domain import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.models.audit_log import AuditLog
from app.models.enums import UserRole
from app.models.event import Event
from app.models.user import User
from app.repositories.audit_log_repo import AuditLogRepositoryProtocol
from app.repositories.booking_repo import BookingRepositoryProtocol
from app.repositories.event_repo import EventRepositoryProtocol
from app.schemas.event import EventCreateRequest, EventSearchParams, EventUpdateRequest

logger = get_logger(__name__)

UnitOfWorkFactory = Callable[[], AbstractContextManager[Any]]


class EventService:
    """Domain service governing event CRUD, search, capacity integrity, and safe deletion."""

    def __init__(
        self,
        event_repo: EventRepositoryProtocol,
        booking_repo: BookingRepositoryProtocol,
        audit_repo: AuditLogRepositoryProtocol,
        uow_factory: UnitOfWorkFactory,
        clock: Callable[[], datetime],
    ) -> None:
        self._event_repo = event_repo
        self._booking_repo = booking_repo
        self._audit_repo = audit_repo
        self._uow_factory = uow_factory
        self._clock = clock

    def create_event(self, payload: EventCreateRequest, actor: User) -> Event:
        """Create a new upcoming event with unique event_code and initial seat inventory."""
        now = self._clock()
        if payload.start_datetime <= now:
            raise BadRequestError(
                code="INVALID_EVENT_DATES",
                message="Event start_datetime must be in the future.",
            )

        try:
            with self._uow_factory():
                if self._event_repo.get_by_code(payload.event_code) is not None:
                    raise ConflictError(
                        code="EVENT_CODE_ALREADY_EXISTS",
                        message=f"Event code '{payload.event_code}' already exists.",
                    )

                event = Event(
                    id=uuid4(),
                    event_code=payload.event_code,
                    name=payload.name,
                    description=payload.description,
                    venue=payload.venue,
                    category=payload.category,
                    start_datetime=payload.start_datetime,
                    end_datetime=payload.end_datetime,
                    ticket_price=payload.ticket_price,
                    total_seats=payload.total_seats,
                    available_seats=payload.total_seats,
                    image_url=payload.image_url,
                    created_at=now,
                    updated_at=now,
                )
                self._event_repo.add(event)
                self._audit_repo.add(
                    AuditLog(
                        id=uuid4(),
                        actor_user_id=actor.id,
                        action="EVENT_CREATED",
                        entity_type="EVENT",
                        entity_id=event.id,
                        metadata_json={"event_code": event.event_code},
                        created_at=now,
                    )
                )
        except IntegrityError as exc:
            raise ConflictError(
                code="EVENT_CODE_ALREADY_EXISTS",
                message=f"Event code '{payload.event_code}' already exists.",
            ) from exc

        logger.info("Created event id=%s code=%s", event.id, event.event_code)
        return event

    def get_event(self, event_id: UUID) -> Event:
        """Fetch an event by UUID or raise NotFoundError."""
        event = self._event_repo.get_by_id(event_id)
        if event is None:
            raise NotFoundError(
                code="EVENT_NOT_FOUND",
                message=f"Event {event_id} was not found.",
            )
        return event

    def search_events(self, params: EventSearchParams, actor: User) -> tuple[list[Event], int]:
        """List or search events; past events are restricted to ADMIN users."""
        if params.include_past and actor.role != UserRole.ADMIN:
            raise ForbiddenError(
                code="ADMIN_REQUIRED",
                message="Only administrators can include past events.",
            )
        now = self._clock()
        return self._event_repo.search(params, now=now)

    def update_event(self, event_id: UUID, payload: EventUpdateRequest, actor: User) -> Event:
        """Update explicitly supplied event fields while protecting committed seat inventory."""
        updates = payload.model_dump(exclude_unset=True)
        now = self._clock()

        try:
            with self._uow_factory():
                event = self._event_repo.get_by_id_for_update(event_id)
                if event is None:
                    raise NotFoundError(
                        code="EVENT_NOT_FOUND",
                        message=f"Event {event_id} was not found.",
                    )

                if "event_code" in updates and updates["event_code"] != event.event_code:
                    existing_code = self._event_repo.get_by_code(updates["event_code"])
                    if existing_code is not None and existing_code.id != event.id:
                        raise ConflictError(
                            code="EVENT_CODE_ALREADY_EXISTS",
                            message=f"Event code '{updates['event_code']}' already exists.",
                        )

                effective_start = updates.get("start_datetime", event.start_datetime)
                effective_end = updates.get("end_datetime", event.end_datetime)
                if effective_end <= effective_start:
                    raise BadRequestError(
                        code="INVALID_EVENT_DATES",
                        message="Event end_datetime must be strictly after start_datetime.",
                    )
                if "start_datetime" in updates and effective_start <= now:
                    raise BadRequestError(
                        code="INVALID_EVENT_DATES",
                        message="Updated start_datetime must be in the future.",
                    )

                if "total_seats" in updates:
                    new_total = int(updates["total_seats"])
                    committed = event.total_seats - event.available_seats
                    if new_total < committed:
                        raise ConflictError(
                            code="INVALID_SEAT_REDUCTION",
                            message=(
                                f"Cannot reduce total_seats to {new_total}; "
                                f"{committed} seats are already committed."
                            ),
                            details={"committed_seats": committed, "requested_total": new_total},
                        )
                    if (
                        new_total < event.total_seats
                        and max(self._booking_repo.assigned_numbers(event.id), default=0)
                        > new_total
                    ):
                        raise ConflictError(
                            code="SEAT_ASSIGNED",
                            message="This change would remove a reserved seat.",
                        )
                    event.total_seats = new_total
                    event.available_seats = new_total - committed

                for field_name in (
                    "event_code",
                    "name",
                    "description",
                    "venue",
                    "category",
                    "start_datetime",
                    "end_datetime",
                    "ticket_price",
                    "image_url",
                ):
                    if field_name in updates:
                        setattr(event, field_name, updates[field_name])

                event.updated_at = now
                self._audit_repo.add(
                    AuditLog(
                        id=uuid4(),
                        actor_user_id=actor.id,
                        action="EVENT_UPDATED",
                        entity_type="EVENT",
                        entity_id=event.id,
                        metadata_json={"updated_fields": sorted(updates.keys())},
                        created_at=now,
                    )
                )
        except IntegrityError as exc:
            raise ConflictError(
                code="EVENT_CODE_ALREADY_EXISTS",
                message="Event code already exists.",
            ) from exc

        logger.info("Updated event id=%s", event.id)
        return event

    def add_seats(self, event_id: UUID, additional_seats: int, actor: User) -> Event:
        """Atomically increase both total_seats and available_seats under a row lock."""
        now = self._clock()
        with self._uow_factory():
            event = self._event_repo.get_by_id_for_update(event_id)
            if event is None:
                raise NotFoundError(
                    code="EVENT_NOT_FOUND",
                    message=f"Event {event_id} was not found.",
                )

            event.total_seats += additional_seats
            event.available_seats += additional_seats
            event.updated_at = now
            self._audit_repo.add(
                AuditLog(
                    id=uuid4(),
                    actor_user_id=actor.id,
                    action="EVENT_SEATS_ADDED",
                    entity_type="EVENT",
                    entity_id=event.id,
                    metadata_json={
                        "additional_seats": additional_seats,
                        "total_seats": event.total_seats,
                        "available_seats": event.available_seats,
                    },
                    created_at=now,
                )
            )
        logger.info("Added %d seats to event id=%s", additional_seats, event.id)
        return event

    def delete_event(self, event_id: UUID, actor: User) -> None:
        """Delete an unbooked event; reject deletion if any booking history exists."""
        now = self._clock()
        with self._uow_factory():
            event = self._event_repo.get_by_id_for_update(event_id)
            if event is None:
                raise NotFoundError(
                    code="EVENT_NOT_FOUND",
                    message=f"Event {event_id} was not found.",
                )

            if self._booking_repo.exists_for_event(event_id):
                raise ConflictError(
                    code="EVENT_HAS_BOOKINGS",
                    message="Cannot delete an event with existing booking records.",
                )

            event_code = event.event_code
            self._event_repo.delete(event)
            self._audit_repo.add(
                AuditLog(
                    id=uuid4(),
                    actor_user_id=actor.id,
                    action="EVENT_DELETED",
                    entity_type="EVENT",
                    entity_id=event_id,
                    metadata_json={"event_code": event_code},
                    created_at=now,
                )
            )
        logger.info("Deleted event id=%s code=%s", event_id, event_code)
