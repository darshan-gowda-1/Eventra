from collections.abc import Callable

from fastapi import APIRouter, Depends, Response, status

from app.core.config import Settings, get_settings
from app.database import check_database_connection
from app.schemas.health import HealthResponse, ReadinessResponse
from app.utils.clock import utc_now

router = APIRouter(tags=["System"])


def get_db_health_checker() -> Callable[[], bool]:
    """Dependency providing the database connectivity check callable."""
    return check_database_connection


@router.get("/health", response_model=HealthResponse, status_code=status.HTTP_200_OK)
def get_health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Liveness probe confirming the FastAPI process is serving requests."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        environment=settings.app_env,
        timestamp=utc_now(),
    )


@router.get("/ready", response_model=ReadinessResponse)
def get_readiness(
    response: Response,
    check_db: Callable[[], bool] = Depends(get_db_health_checker),
) -> ReadinessResponse:
    """Readiness probe verifying live PostgreSQL connectivity."""
    is_connected = check_db()
    if not is_connected:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessResponse(
            status="unavailable",
            database="disconnected",
            timestamp=utc_now(),
        )

    return ReadinessResponse(
        status="ready",
        database="connected",
        timestamp=utc_now(),
    )
