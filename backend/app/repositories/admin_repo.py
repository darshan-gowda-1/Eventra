from datetime import datetime
from decimal import Decimal
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import case, desc, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.audit_log import AuditLog
from app.models.booking import Booking
from app.models.enums import BookingStatus
from app.models.event import Event
from app.models.user import User


class AdminReadRepositoryProtocol(Protocol):
    """Read-only aggregation and audit query contract for Admin Studio."""

    def get_analytics(
        self,
        now: datetime,
        start_date: datetime | None,
        end_date: datetime | None,
    ) -> dict[str, Any]: ...

    def list_all_bookings(
        self,
        status: BookingStatus | None,
        event_id: UUID | None,
        search: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[Booking], int]: ...

    def list_audit_logs(
        self,
        action: str | None,
        entity_type: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[AuditLog], int]: ...


class SqlAlchemyAdminReadRepository:
    """SQLAlchemy 2.0 aggregation and audit queries against PostgreSQL."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_analytics(
        self,
        now: datetime,
        start_date: datetime | None,
        end_date: datetime | None,
    ) -> dict[str, Any]:
        event_stats = self._session.execute(
            select(
                func.count(Event.id),
                func.coalesce(
                    func.sum(case((Event.start_datetime > now, 1), else_=0)),
                    0,
                ),
                func.coalesce(func.sum(Event.total_seats), 0),
                func.coalesce(func.sum(Event.available_seats), 0),
            )
        ).one()

        booking_stats = self._session.execute(
            select(
                func.coalesce(
                    func.sum(case((Booking.status == BookingStatus.CONFIRMED, 1), else_=0)),
                    0,
                ),
                func.coalesce(
                    func.sum(case((Booking.status == BookingStatus.CANCELLED, 1), else_=0)),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (Booking.status == BookingStatus.CONFIRMED, Booking.ticket_quantity),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (Booking.status == BookingStatus.CONFIRMED, Booking.total_price),
                            else_=Decimal("0.00"),
                        )
                    ),
                    Decimal("0.00"),
                ),
            )
        ).one()

        trend_conditions = []
        if start_date is not None:
            trend_conditions.append(Booking.booked_at >= start_date)
        if end_date is not None:
            trend_conditions.append(Booking.booked_at <= end_date)

        day_col = func.date(func.timezone("UTC", Booking.booked_at))
        trend_rows = self._session.execute(
            select(
                day_col.label("day"),
                func.coalesce(
                    func.sum(case((Booking.status == BookingStatus.CONFIRMED, 1), else_=0)),
                    0,
                ),
                func.coalesce(
                    func.sum(case((Booking.status == BookingStatus.CANCELLED, 1), else_=0)),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (Booking.status == BookingStatus.CONFIRMED, Booking.ticket_quantity),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (Booking.status == BookingStatus.CONFIRMED, Booking.total_price),
                            else_=Decimal("0.00"),
                        )
                    ),
                    Decimal("0.00"),
                ),
            )
            .where(*trend_conditions)
            .group_by(day_col)
            .order_by(day_col)
        ).all()

        booking_trends = [
            {
                "date": str(row[0]),
                "confirmed_bookings": int(row[1]),
                "cancelled_bookings": int(row[2]),
                "tickets_booked": int(row[3]),
                "revenue": Decimal(row[4]),
            }
            for row in trend_rows
        ]

        confirmed_tickets_expr = func.coalesce(
            func.sum(
                case(
                    (Booking.status == BookingStatus.CONFIRMED, Booking.ticket_quantity),
                    else_=0,
                )
            ),
            0,
        )
        revenue_expr = func.coalesce(
            func.sum(
                case(
                    (Booking.status == BookingStatus.CONFIRMED, Booking.total_price),
                    else_=Decimal("0.00"),
                )
            ),
            Decimal("0.00"),
        )
        top_rows = self._session.execute(
            select(
                Event.id,
                Event.event_code,
                Event.name,
                Event.category,
                confirmed_tickets_expr.label("confirmed_tickets"),
                Event.total_seats,
                Event.available_seats,
                revenue_expr.label("revenue"),
            )
            .outerjoin(Booking, Booking.event_id == Event.id)
            .group_by(Event.id)
            .order_by(desc("confirmed_tickets"), desc("revenue"), Event.name)
            .limit(5)
        ).all()

        top_events = [
            {
                "event_id": row[0],
                "event_code": row[1],
                "name": row[2],
                "category": row[3],
                "confirmed_tickets": int(row[4]),
                "total_seats": int(row[5]),
                "available_seats": int(row[6]),
                "revenue": Decimal(row[7]),
            }
            for row in top_rows
        ]

        return {
            "total_events": int(event_stats[0] or 0),
            "upcoming_events": int(event_stats[1] or 0),
            "total_seats": int(event_stats[2] or 0),
            "available_seats": int(event_stats[3] or 0),
            "confirmed_bookings": int(booking_stats[0] or 0),
            "cancelled_bookings": int(booking_stats[1] or 0),
            "tickets_booked": int(booking_stats[2] or 0),
            "confirmed_revenue": Decimal(booking_stats[3] or Decimal("0.00")),
            "booking_trends": booking_trends,
            "top_events": top_events,
        }

    def list_all_bookings(
        self,
        status: BookingStatus | None,
        event_id: UUID | None,
        search: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[Booking], int]:
        conditions = []
        if status is not None:
            conditions.append(Booking.status == status)
        if event_id is not None:
            conditions.append(Booking.event_id == event_id)

        base = (
            select(Booking)
            .join(User, Booking.user_id == User.id)
            .join(Event, Booking.event_id == Event.id)
        )
        if search and search.strip():
            term = f"%{search.strip()}%"
            conditions.append(
                or_(
                    Booking.booking_reference.ilike(term),
                    User.email.ilike(term),
                    User.full_name.ilike(term),
                    Event.name.ilike(term),
                    Event.event_code.ilike(term),
                )
            )

        count_stmt = (
            select(func.count(Booking.id))
            .select_from(Booking)
            .join(User, Booking.user_id == User.id)
            .join(Event, Booking.event_id == Event.id)
            .where(*conditions)
        )
        total = int(self._session.scalar(count_stmt) or 0)

        offset = (page - 1) * page_size
        query = (
            base.options(joinedload(Booking.user), joinedload(Booking.event))
            .where(*conditions)
            .order_by(desc(Booking.booked_at), desc(Booking.id))
            .offset(offset)
            .limit(page_size)
        )
        items = list(self._session.scalars(query).all())
        return items, total

    def list_audit_logs(
        self,
        action: str | None,
        entity_type: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[AuditLog], int]:
        conditions = []
        if action and action.strip():
            conditions.append(func.lower(AuditLog.action) == action.strip().lower())
        if entity_type and entity_type.strip():
            conditions.append(func.lower(AuditLog.entity_type) == entity_type.strip().lower())

        count_stmt = select(func.count(AuditLog.id)).where(*conditions)
        total = int(self._session.scalar(count_stmt) or 0)

        offset = (page - 1) * page_size
        query = (
            select(AuditLog)
            .options(joinedload(AuditLog.actor_user))
            .where(*conditions)
            .order_by(desc(AuditLog.created_at), desc(AuditLog.id))
            .offset(offset)
            .limit(page_size)
        )
        items = list(self._session.scalars(query).all())
        return items, total
