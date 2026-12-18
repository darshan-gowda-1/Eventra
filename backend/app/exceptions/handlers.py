from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import get_logger, request_id_ctx
from app.exceptions.domain import DomainError
from app.utils.clock import utc_now

logger = get_logger(__name__)

_SENSITIVE_FIELDS = {"password", "refresh_token", "access_token", "token"}


def _build_error_payload(
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
            "request_id": request_id_ctx.get(),
            "timestamp": utc_now().isoformat().replace("+00:00", "Z"),
        }
    }


def _sanitize_validation_errors(errors: list[Any]) -> list[dict[str, Any]]:
    sanitized: list[dict[str, Any]] = []
    for err in errors:
        loc = [str(part) for part in err.get("loc", [])]
        entry: dict[str, Any] = {
            "field": ".".join(loc),
            "message": err.get("msg", "Invalid value"),
            "type": err.get("type", "validation_error"),
        }
        if not any(part.lower() in _SENSITIVE_FIELDS for part in loc) and "input" in err:
            entry["input"] = err["input"]
        sanitized.append(entry)
    return sanitized


def register_exception_handlers(app: FastAPI) -> None:
    """Register unified exception handlers on the FastAPI application."""

    @app.exception_handler(DomainError)
    async def handle_domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_build_error_payload(exc.code, exc.message, exc.details),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        sanitized = _sanitize_validation_errors(list(exc.errors()))
        return JSONResponse(
            status_code=422,
            content=_build_error_payload(
                code="VALIDATION_ERROR",
                message="Request validation failed.",
                details={"errors": sanitized},
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled application error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content=_build_error_payload(
                code="INTERNAL_SERVER_ERROR",
                message="An unexpected internal error occurred.",
            ),
        )
