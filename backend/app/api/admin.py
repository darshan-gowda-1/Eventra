from fastapi import APIRouter, Depends, Query, status

from app.dependencies.auth import require_admin
from app.dependencies.services import get_admin_service
from app.models.user import User
from app.schemas.admin import (
    AdminActivityQuery,
    AdminAnalyticsQuery,
    AdminAnalyticsResponse,
    AdminBookingResponse,
    AdminBookingsQuery,
    AuditLogResponse,
)
from app.schemas.common import PaginatedResponse
from app.services.admin_service import AdminService

router = APIRouter(
    prefix="/admin",
    tags=["Administration"],
    dependencies=[Depends(require_admin)],
)


@router.get(
    "/analytics",
    response_model=AdminAnalyticsResponse,
    status_code=status.HTTP_200_OK,
)
def get_admin_analytics(
    query: AdminAnalyticsQuery = Query(),
    _admin: User = Depends(require_admin),
    admin_service: AdminService = Depends(get_admin_service),
) -> AdminAnalyticsResponse:
    """Return real database-derived metrics, trends, and top events (Admin only)."""
    start_dt, end_dt = query.normalized_bounds()
    return admin_service.get_analytics(start_date=start_dt, end_date=end_dt)


@router.get(
    "/bookings",
    response_model=PaginatedResponse[AdminBookingResponse],
    status_code=status.HTTP_200_OK,
)
def list_admin_bookings(
    query: AdminBookingsQuery = Query(),
    _admin: User = Depends(require_admin),
    admin_service: AdminService = Depends(get_admin_service),
) -> PaginatedResponse[AdminBookingResponse]:
    """List bookings across all customers with search and status filters (Admin only)."""
    items, total = admin_service.list_bookings(
        status=query.status,
        event_id=query.event_id,
        search=query.search,
        page=query.page,
        page_size=query.page_size,
    )
    return PaginatedResponse[AdminBookingResponse](
        items=[AdminBookingResponse.model_validate(item) for item in items],
        total=total,
        page=query.page,
        page_size=query.page_size,
    )


@router.get(
    "/activity",
    response_model=PaginatedResponse[AuditLogResponse],
    status_code=status.HTTP_200_OK,
)
def list_admin_activity(
    query: AdminActivityQuery = Query(),
    _admin: User = Depends(require_admin),
    admin_service: AdminService = Depends(get_admin_service),
) -> PaginatedResponse[AuditLogResponse]:
    """Return paginated immutable audit log entries (Admin only)."""
    items, total = admin_service.list_activity(
        action=query.action,
        entity_type=query.entity_type,
        page=query.page,
        page_size=query.page_size,
    )
    return PaginatedResponse[AuditLogResponse](
        items=items,
        total=total,
        page=query.page,
        page_size=query.page_size,
    )
