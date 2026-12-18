from datetime import datetime
from typing import Any, ClassVar, Protocol
from uuid import UUID

from sqlalchemy import asc, desc, func, select, text
from sqlalchemy.orm import Session

from app.models.event import Event
from app.schemas.event import EventSearchParams


class EventRepositoryProtocol(Protocol):
    """Persistence contract for Event entities."""

    def get_by_id(self, event_id: UUID) -> Event | None: ...

    def get_by_id_for_update(self, event_id: UUID) -> Event | None: ...

    def get_by_code(self, event_code: str) -> Event | None: ...

    def add(self, event: Event) -> None: ...

    def delete(self, event: Event) -> None: ...

    def search(self, params: EventSearchParams, now: datetime) -> tuple[list[Event], int]: ...


class SqlAlchemyEventRepository:
    """SQLAlchemy 2.0 repository for Event persistence and search."""

    _SORT_COLUMNS: ClassVar[dict[str, Any]] = {
        "start_datetime": Event.start_datetime,
        "ticket_price": Event.ticket_price,
        "created_at": Event.created_at,
        "name": Event.name,
    }

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, event_id: UUID) -> Event | None:
        return self._session.get(Event, event_id)

    def get_by_id_for_update(self, event_id: UUID) -> Event | None:
        bind = self._session.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            self._session.execute(text("SET LOCAL lock_timeout = '30000ms'"))
        stmt = (
            select(Event)
            .where(Event.id == event_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.scalar(stmt)

    def get_by_code(self, event_code: str) -> Event | None:
        normalized = event_code.strip().upper()
        stmt = select(Event).where(Event.event_code == normalized)
        return self._session.scalar(stmt)

    def add(self, event: Event) -> None:
        self._session.add(event)

    def delete(self, event: Event) -> None:
        self._session.delete(event)

    def search(self, params: EventSearchParams, now: datetime) -> tuple[list[Event], int]:
        conditions = []
        if not params.include_past:
            conditions.append(Event.start_datetime > now)
        if params.name:
            conditions.append(Event.name.ilike(f"%{params.name}%"))
        if params.venue:
            conditions.append(Event.venue.ilike(f"%{params.venue}%"))
        if params.category:
            conditions.append(func.lower(Event.category) == params.category.lower())
        if params.start_date is not None:
            conditions.append(Event.start_datetime >= params.start_date)
        if params.end_date is not None:
            conditions.append(Event.start_datetime <= params.end_date)
        if params.min_price is not None:
            conditions.append(Event.ticket_price >= params.min_price)
        if params.max_price is not None:
            conditions.append(Event.ticket_price <= params.max_price)

        count_stmt = select(func.count(Event.id)).where(*conditions)
        total = int(self._session.scalar(count_stmt) or 0)

        sort_col = self._SORT_COLUMNS[params.sort_by]
        primary_order = desc(sort_col) if params.sort_order == "desc" else asc(sort_col)
        offset = (params.page - 1) * params.page_size

        query = (
            select(Event)
            .where(*conditions)
            .order_by(primary_order, asc(Event.id))
            .offset(offset)
            .limit(params.page_size)
        )
        items = list(self._session.scalars(query).all())
        return items, total
