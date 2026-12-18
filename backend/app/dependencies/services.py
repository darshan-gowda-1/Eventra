from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database import get_db, transaction_scope
from app.repositories.admin_repo import SqlAlchemyAdminReadRepository
from app.repositories.audit_log_repo import SqlAlchemyAuditLogRepository
from app.repositories.booking_repo import SqlAlchemyBookingRepository
from app.repositories.event_repo import SqlAlchemyEventRepository
from app.repositories.refresh_token_repo import SqlAlchemyRefreshTokenRepository
from app.repositories.user_repo import SqlAlchemyUserRepository
from app.services.admin_service import AdminService
from app.services.auth_service import AuthService
from app.services.booking_service import BookingService
from app.services.event_service import EventService
from app.utils.clock import utc_now


def get_auth_service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthService:
    """Wire AuthService with SQLAlchemy repositories and transaction scope."""
    return AuthService(
        user_repo=SqlAlchemyUserRepository(db),
        refresh_token_repo=SqlAlchemyRefreshTokenRepository(db),
        audit_repo=SqlAlchemyAuditLogRepository(db),
        uow_factory=lambda: transaction_scope(db),
        settings=settings,
        clock=utc_now,
    )


def get_event_service(db: Session = Depends(get_db)) -> EventService:
    """Wire EventService with SQLAlchemy repositories and transaction scope."""
    return EventService(
        event_repo=SqlAlchemyEventRepository(db),
        booking_repo=SqlAlchemyBookingRepository(db),
        audit_repo=SqlAlchemyAuditLogRepository(db),
        uow_factory=lambda: transaction_scope(db),
        clock=utc_now,
    )


def get_booking_service(db: Session = Depends(get_db)) -> BookingService:
    """Wire BookingService with SQLAlchemy repositories and transaction scope."""
    return BookingService(
        event_repo=SqlAlchemyEventRepository(db),
        booking_repo=SqlAlchemyBookingRepository(db),
        audit_repo=SqlAlchemyAuditLogRepository(db),
        uow_factory=lambda: transaction_scope(db),
        clock=utc_now,
    )


def get_admin_service(db: Session = Depends(get_db)) -> AdminService:
    """Wire AdminService with SQLAlchemy read repository."""
    return AdminService(
        admin_repo=SqlAlchemyAdminReadRepository(db),
        clock=utc_now,
    )
