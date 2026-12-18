from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from app.models.audit_log import AuditLog
from app.models.booking import Booking
from app.models.enums import BookingStatus
from app.repositories.admin_repo import AdminReadRepositoryProtocol
from app.schemas.admin import AdminAnalyticsResponse, AuditLogResponse


class AdminService:
    """Domain service powering administrative analytics, booking oversight, and audit views."""

    def __init__(
        self,
        admin_repo: AdminReadRepositoryProtocol,
        clock: Callable[[], datetime],
    ) -> None:
        self._admin_repo = admin_repo
        self._clock = clock

    def get_analytics(
        self,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> AdminAnalyticsResponse:
        """Compute live platform metrics, booking trends, and top events."""
        raw = self._admin_repo.get_analytics(
            now=self._clock(),
            start_date=start_date,
            end_date=end_date,
        )
        return AdminAnalyticsResponse.model_validate(raw)

    def list_bookings(
        self,
        status: BookingStatus | None = None,
        event_id: UUID | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Booking], int]:
        """List all customer bookings for admin review."""
        return self._admin_repo.list_all_bookings(
            status=status,
            event_id=event_id,
            search=search,
            page=page,
            page_size=page_size,
        )

    def list_activity(
        self,
        action: str | None = None,
        entity_type: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[AuditLogResponse], int]:
        """List immutable audit log records ordered most-recent first."""
        rows, total = self._admin_repo.list_audit_logs(
            action=action,
            entity_type=entity_type,
            page=page,
            page_size=page_size,
        )
        mapped = [self._map_audit(row) for row in rows]
        return mapped, total

    @staticmethod
    def _map_audit(row: AuditLog) -> AuditLogResponse:
        actor = row.actor_user
        return AuditLogResponse(
            id=row.id,
            actor_user_id=row.actor_user_id,
            actor_email=actor.email if actor else None,
            actor_full_name=actor.full_name if actor else None,
            action=row.action,
            entity_type=row.entity_type,
            entity_id=row.entity_id,
            metadata=row.metadata_json,
            created_at=row.created_at,
        )
