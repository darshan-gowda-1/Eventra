from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError

from app.core.logging import get_logger
from app.exceptions.domain import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.models.audit_log import AuditLog
from app.models.booking import Booking
from app.models.enums import BookingStatus
from app.models.event import Event
from app.models.user import User
from app.repositories.audit_log_repo import AuditLogRepositoryProtocol
from app.repositories.booking_repo import BookingRepositoryProtocol
from app.repositories.event_repo import EventRepositoryProtocol

logger = get_logger(__name__)

UnitOfWorkFactory = Callable[[], AbstractContextManager[Any]]


def _generate_booking_reference() -> str:
    return f"EVT-{uuid4().hex[:10].upper()}"


class BookingService:
    """Domain service orchestrating transactional ticket booking and cancellation."""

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

    def _inventory(self, event: Event) -> tuple[int, set[int]]:
        # Before revision 0004, reservations only had quantities. Keep that many
        # low numbers off sale. The prefix can only shrink as old tickets cancel.
        assigned = self._booking_repo.assigned_numbers(event.id)
        prefix = event.total_seats - event.available_seats - len(assigned)
        return max(prefix, 0), assigned

    def seat_map(self, event_id: UUID) -> dict[str, int | list[int] | str]:
        with self._uow_factory():
            event = self._event_repo.get_by_id_for_update(event_id)
            if event is None:
                raise NotFoundError(code="EVENT_NOT_FOUND", message="Event not found.")
            prefix, occupied = self._inventory(event)
            return {
                "total_seats": event.total_seats,
                "blocked_through": prefix,
                "occupied": sorted(occupied),
                "ticket_price": str(event.ticket_price),
            }

    def book_event(
        self,
        event_id: UUID,
        tickets: int,
        actor: User,
        seat_numbers: list[int],
        idempotency_key: str | None = None,
    ) -> tuple[Booking, bool]:
        """Atomically reserve tickets, deduct available seats, and snapshot pricing.

        Returns `(booking, is_idempotent_replay)`.
        """
        selection = sorted(seat_numbers)
        normalized_idem = idempotency_key.strip() if idempotency_key else None

        try:
            with self._uow_factory():
                event = self._event_repo.get_by_id_for_update(event_id)
                if event is None:
                    raise NotFoundError(
                        code="EVENT_NOT_FOUND",
                        message=f"Event {event_id} was not found.",
                    )

                now = self._clock()
                if normalized_idem is not None:
                    existing = self._booking_repo.get_by_idempotency_key(
                        user_id=actor.id,
                        event_id=event_id,
                        idempotency_key=normalized_idem,
                    )
                    if existing is not None:
                        if (
                            existing.ticket_quantity != tickets
                            or existing.seat_numbers != selection
                        ):
                            raise ConflictError(
                                code="IDEMPOTENCY_KEY_CONFLICT",
                                message=(
                                    "Idempotency-Key was already used with a different "
                                    "seat selection."
                                ),
                            )
                        logger.info(
                            "Idempotent booking replay booking_id=%s user_id=%s event_id=%s",
                            existing.id,
                            actor.id,
                            event_id,
                        )
                        return existing, True

                if event.start_datetime <= now:
                    raise ConflictError(
                        code="CANNOT_BOOK_PAST_EVENT",
                        message="Cannot book tickets for an event that has already started.",
                    )

                if event.available_seats < tickets:
                    raise ConflictError(
                        code="INSUFFICIENT_SEATS",
                        message=(
                            f"Only {event.available_seats} seat(s) available for "
                            f"event '{event.event_code}'."
                        ),
                        details={
                            "event_id": str(event.id),
                            "available_seats": event.available_seats,
                            "requested_tickets": tickets,
                        },
                    )

                prefix, occupied = self._inventory(event)
                if (
                    not 1 <= tickets <= 100
                    or len(selection) != tickets
                    or len(set(selection)) != tickets
                    or any(n <= prefix or n > event.total_seats or n in occupied for n in selection)
                ):
                    raise ConflictError(
                        code="SEAT_UNAVAILABLE",
                        message="Selected seats are unavailable. Check the updated map.",
                    )
                unit_price = event.ticket_price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                total_price = (unit_price * tickets).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )

                event.available_seats -= tickets
                event.updated_at = now

                booking = Booking(
                    id=uuid4(),
                    booking_reference=_generate_booking_reference(),
                    user_id=actor.id,
                    event_id=event.id,
                    ticket_quantity=tickets,
                    seat_numbers=selection,
                    unit_price=unit_price,
                    total_price=total_price,
                    status=BookingStatus.CONFIRMED,
                    booked_at=now,
                    cancelled_at=None,
                    idempotency_key=normalized_idem,
                )
                self._booking_repo.add(booking)
                self._audit_repo.add(
                    AuditLog(
                        id=uuid4(),
                        actor_user_id=actor.id,
                        action="BOOKING_CREATED",
                        entity_type="BOOKING",
                        entity_id=booking.id,
                        metadata_json={
                            "event_id": str(event.id),
                            "ticket_quantity": tickets,
                            "unit_price": f"{unit_price:.2f}",
                            "total_price": f"{total_price:.2f}",
                        },
                        created_at=now,
                    )
                )
        except IntegrityError as exc:
            if normalized_idem is not None:
                winning = self._booking_repo.get_by_idempotency_key(
                    user_id=actor.id,
                    event_id=event_id,
                    idempotency_key=normalized_idem,
                )
                if winning is not None:
                    if winning.ticket_quantity != tickets or winning.seat_numbers != selection:
                        raise ConflictError(
                            code="IDEMPOTENCY_KEY_CONFLICT",
                            message=(
                                "Idempotency-Key was already used with a different seat selection."
                            ),
                        ) from exc
                    return winning, True
            raise ConflictError(
                code="BOOKING_CONFLICT",
                message="Booking could not be completed due to a concurrent conflict.",
            ) from exc

        logger.info(
            "Confirmed booking_id=%s ref=%s user_id=%s event_id=%s tickets=%d",
            booking.id,
            booking.booking_reference,
            actor.id,
            event_id,
            tickets,
        )
        return booking, False

    def cancel_booking(self, booking_id: UUID, actor: User) -> Booking:
        """Cancel a user's confirmed booking before event start and restore seats atomically."""
        now = self._clock()
        with self._uow_factory():
            peek = self._booking_repo.get_by_id(booking_id)
            if peek is None:
                raise NotFoundError(
                    code="BOOKING_NOT_FOUND",
                    message=f"Booking {booking_id} was not found.",
                )

            # Canonical lock order: events -> bookings prevents circular deadlocks
            event = self._event_repo.get_by_id_for_update(peek.event_id)
            if event is None:
                raise NotFoundError(
                    code="EVENT_NOT_FOUND",
                    message=f"Event {peek.event_id} was not found.",
                )

            booking = self._booking_repo.get_by_id_for_update(booking_id)
            if booking is None:
                raise NotFoundError(
                    code="BOOKING_NOT_FOUND",
                    message=f"Booking {booking_id} was not found.",
                )

            if booking.user_id != actor.id:
                raise ForbiddenError(
                    code="BOOKING_OWNERSHIP_REQUIRED",
                    message="You can only cancel your own bookings.",
                )

            if booking.status == BookingStatus.CANCELLED:
                raise ConflictError(
                    code="BOOKING_ALREADY_CANCELLED",
                    message="This booking has already been cancelled.",
                )

            if event.start_datetime <= now:
                raise ConflictError(
                    code="EVENT_ALREADY_STARTED",
                    message="Cannot cancel a booking after the event has started.",
                )

            booking.status = BookingStatus.CANCELLED
            booking.cancelled_at = now
            event.available_seats += booking.ticket_quantity
            event.updated_at = now

            self._audit_repo.add(
                AuditLog(
                    id=uuid4(),
                    actor_user_id=actor.id,
                    action="BOOKING_CANCELLED",
                    entity_type="BOOKING",
                    entity_id=booking.id,
                    metadata_json={
                        "event_id": str(event.id),
                        "restored_seats": booking.ticket_quantity,
                    },
                    created_at=now,
                )
            )

        logger.info(
            "Cancelled booking_id=%s user_id=%s event_id=%s restored_seats=%d",
            booking.id,
            actor.id,
            event.id,
            booking.ticket_quantity,
        )
        return booking

    def list_my_bookings(
        self,
        actor: User,
        status: BookingStatus | None = None,
        period: Literal["upcoming", "past", "cancelled"] | None = None,
        page: int = 1,
        page_size: int = 12,
    ) -> tuple[list[Booking], int]:
        """Return paginated booking history belonging exclusively to actor."""
        if period == "cancelled":
            status = BookingStatus.CANCELLED
        elif period in {"upcoming", "past"}:
            status = BookingStatus.CONFIRMED
        starts_after = self._clock() if period == "upcoming" else None
        starts_before = self._clock() if period == "past" else None
        return self._booking_repo.list_by_user(
            user_id=actor.id,
            status=status,
            page=page,
            page_size=page_size,
            event_starts_after=starts_after,
            event_starts_before=starts_before,
        )
