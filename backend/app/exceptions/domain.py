from typing import Any


class DomainError(Exception):
    """Base domain exception mapped cleanly to HTTP error responses."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}
        self.headers = headers or {}


class BadRequestError(DomainError):
    """Raised when an operation violates a business rule on request inputs or dates."""

    def __init__(
        self,
        code: str = "BAD_REQUEST",
        message: str = "Invalid business operation.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(code=code, message=message, status_code=400, details=details)


class UnauthorizedError(DomainError):
    """Raised when authentication credentials or tokens are missing, expired, or invalid."""

    def __init__(
        self,
        code: str = "AUTHENTICATION_REQUIRED",
        message: str = "Authentication credentials are invalid or missing.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            status_code=401,
            details=details,
            headers={"WWW-Authenticate": "Bearer"},
        )


class ForbiddenError(DomainError):
    """Raised when an authenticated actor lacks required permissions."""

    def __init__(
        self,
        code: str = "FORBIDDEN",
        message: str = "You do not have permission to perform this action.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(code=code, message=message, status_code=403, details=details)


class NotFoundError(DomainError):
    """Raised when a requested resource does not exist."""

    def __init__(
        self,
        code: str = "RESOURCE_NOT_FOUND",
        message: str = "Requested resource was not found.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(code=code, message=message, status_code=404, details=details)


class ConflictError(DomainError):
    """Raised on uniqueness or state-transition conflicts."""

    def __init__(
        self,
        code: str = "CONFLICT",
        message: str = "Operation conflicts with current resource state.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(code=code, message=message, status_code=409, details=details)


class RateLimitExceededError(DomainError):
    """Raised when a client exceeds the configured request rate limit."""

    def __init__(
        self,
        retry_after_seconds: int = 60,
        message: str = "Too many authentication requests. Please try again later.",
    ) -> None:
        super().__init__(
            code="RATE_LIMIT_EXCEEDED",
            message=message,
            status_code=429,
            details={"retry_after_seconds": retry_after_seconds},
            headers={"Retry-After": str(retry_after_seconds)},
        )
