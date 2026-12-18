from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.bookings import router as bookings_router
from app.api.events import router as events_router
from app.api.health import router as health_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, get_logger
from app.exceptions.handlers import register_exception_handlers
from app.middleware.request_id import RequestIdMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Application startup and shutdown lifecycle hook."""
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info("Starting %s in %s environment", settings.app_name, settings.app_env)
    yield
    logger.info("Shutting down %s", settings.app_name)


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Create and configure the EVENTRA FastAPI application instance."""
    settings = settings_override or get_settings()
    configure_logging(settings.log_level)

    is_prod = settings.app_env.lower() == "production"
    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="EVENTRA Event Ticket Booking System API",
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        openapi_url=None if is_prod else "/openapi.json",
        lifespan=lifespan,
    )

    register_exception_handlers(application)
    application.add_middleware(SecurityHeadersMiddleware, is_production=is_prod)
    application.add_middleware(RequestIdMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-Request-Id",
            "X-Requested-With",
        ],
    )

    application.include_router(health_router, prefix=settings.api_prefix)
    application.include_router(auth_router, prefix=settings.api_prefix)
    application.include_router(events_router, prefix=settings.api_prefix)
    application.include_router(bookings_router, prefix=settings.api_prefix)
    application.include_router(admin_router, prefix=settings.api_prefix)
    return application


app = create_app()
