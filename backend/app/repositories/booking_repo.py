from datetime import datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy import desc, func, select, text
from sqlalchemy.orm import Session, joinedload

from app.models.booking import Booking
from app.models.enums import BookingStatus
from app.models.event import Event


class BookingRepositoryProtocol(Protocol):
    """Persistence contract for Booking entities and inventory queries."""

    def assigned_numbers(self, event_id: UUID) -> set[int]: ...

    def exists_for_event(self, event_id: UUID) -> bool: ...

    def get_by_id(self, booking_id: UUID) -> Booking | None: ...

    def get_by_id_for_update(self, booking_id: UUID) -> Booking | None: ...

    def get_by_idempotency_key(
        self,
        user_id: UUID,
        event_id: UUID,
        idempotency_key: str,
    ) -> Booking | None: ...

    def add(self, booking: Booking) -> None: ...

    def list_by_user(
        self,
        user_id: UUID,
        status: BookingStatus | None,
        page: int,
        page_size: int,
        event_starts_after: datetime | None = None,
        event_starts_before: datetime | None = None,
    ) -> tuple[list[Booking], int]: ...


class SqlAlchemyBookingRepository:
    """SQLAlchemy 2.0 repository for Booking persistence and row-locked queries."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def assigned_numbers(self, event_id: UUID) -> set[int]:
        rows = self._session.scalars(
            select(Booking.seat_numbers).where(
                Booking.event_id == event_id, Booking.status == BookingStatus.CONFIRMED
            )
        )
        return {number for row in rows for number in row}

    def exists_for_event(self, event_id: UUID) -> bool:
        stmt = select(Booking.id).where(Booking.event_id == event_id).limit(1)
        return self._session.scalar(stmt) is not None

    def get_by_id(self, booking_id: UUID) -> Booking | None:
        stmt = select(Booking).options(joinedload(Booking.event)).where(Booking.id == booking_id)
        return self._session.scalar(stmt)

    def get_by_id_for_update(self, booking_id: UUID) -> Booking | None:
        bind = self._session.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            self._session.execute(text("SET LOCAL lock_timeout = '15000ms'"))
        stmt = (
            select(Booking)
            .options(joinedload(Booking.event))
            .where(Booking.id == booking_id)
            .with_for_update(of=Booking)
            .execution_options(populate_existing=True)
        )
        return self._session.scalar(stmt)

    def get_by_idempotency_key(
        self,
        user_id: UUID,
        event_id: UUID,
        idempotency_key: str,
    ) -> Booking | None:
        stmt = (
            select(Booking)
            .options(joinedload(Booking.event))
            .where(
                Booking.user_id == user_id,
                Booking.event_id == event_id,
                Booking.idempotency_key == idempotency_key,
            )
        )
        return self._session.scalar(stmt)

    def add(self, booking: Booking) -> None:
        self._session.add(booking)

    def list_by_user(
        self,
        user_id: UUID,
        status: BookingStatus | None,
        page: int,
        page_size: int,
        event_starts_after: datetime | None = None,
        event_starts_before: datetime | None = None,
    ) -> tuple[list[Booking], int]:
        conditions = [Booking.user_id == user_id]
        if status is not None:
            conditions.append(Booking.status == status)
        if event_starts_after is not None or event_starts_before is not None:
            if event_starts_after is not None:
                conditions.append(Event.start_datetime > event_starts_after)
            if event_starts_before is not None:
                conditions.append(Event.start_datetime <= event_starts_before)

        count_stmt = select(func.count(Booking.id)).join(Event).where(*conditions)
        total = int(self._session.scalar(count_stmt) or 0)

        offset = (page - 1) * page_size
        query = (
            select(Booking)
            .options(joinedload(Booking.event))
            .join(Event)
            .where(*conditions)
            .order_by(desc(Booking.booked_at), desc(Booking.id))
            .offset(offset)
            .limit(page_size)
        )
        items = list(self._session.scalars(query).all())
        return items, total
