from urllib.parse import urlparse

from fastapi import APIRouter, Body, Cookie, Depends, Request, Response, status

from app.core.config import Settings, get_settings
from app.core.rate_limit import enforce_auth_rate_limit
from app.dependencies.auth import get_current_user
from app.dependencies.services import get_auth_service
from app.exceptions.domain import ForbiddenError, UnauthorizedError
from app.models.user import User
from app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterRequest,
    UserResponse,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _verify_cookie_csrf_origin(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    """Block cross-site cookie-auth POSTs from untrusted Origin/Referer headers."""
    origin = request.headers.get("Origin")
    if origin is None:
        referer = request.headers.get("Referer")
        if referer:
            parsed = urlparse(referer)
            if parsed.scheme and parsed.netloc:
                origin = f"{parsed.scheme}://{parsed.netloc}"

    if origin == "null":
        raise ForbiddenError(
            code="CSRF_ORIGIN_MISMATCH",
            message="Cross-site request origin is not permitted.",
        )
    if origin is None:
        return

    allowed_origins = set(settings.cors_origins)
    # In non-production, also allow same-host loopback/TestClient requests (e.g., Vite proxy)
    if settings.app_env.lower() != "production":
        host_val = request.headers.get("Host")
        if host_val:
            primary_host = host_val.split(",")[0].strip()
            hostname = primary_host.split(":")[0].lower()
            if hostname in {"localhost", "127.0.0.1", "testserver"}:
                allowed_origins.add(f"http://{primary_host}")
                allowed_origins.add(f"https://{primary_host}")

    if origin not in allowed_origins:
        raise ForbiddenError(
            code="CSRF_ORIGIN_MISMATCH",
            message="Cross-site request origin is not permitted.",
        )


def _set_refresh_cookie(response: Response, refresh_token: str, settings: Settings) -> None:
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=refresh_token,
        httponly=True,
        secure=settings.is_cookie_secure,
        samesite="lax",
        max_age=settings.refresh_token_expire_days * 24 * 60 * 60,
        path="/api/auth",
        domain=settings.cookie_domain,
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path="/api/auth",
        domain=settings.cookie_domain,
        httponly=True,
        secure=settings.is_cookie_secure,
        samesite="lax",
    )


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
def register(
    payload: RegisterRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> UserResponse:
    """Register a new customer user account."""
    user = auth_service.register(
        full_name=payload.full_name,
        email=payload.email,
        password=payload.password,
    )
    return UserResponse.model_validate(user)


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
def login(
    payload: LoginRequest,
    response: Response,
    settings: Settings = Depends(get_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthTokenResponse:
    """Authenticate credentials and issue access token + HttpOnly refresh cookie."""
    tokens = auth_service.login(email=payload.email, password=payload.password)
    _set_refresh_cookie(response, tokens.refresh_token, settings)
    return AuthTokenResponse.model_validate(tokens)


@router.post(
    "/refresh",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(_verify_cookie_csrf_origin), Depends(enforce_auth_rate_limit)],
)
def refresh_tokens(
    response: Response,
    payload: RefreshTokenRequest | None = Body(default=None),
    refresh_cookie: str | None = Cookie(default=None, alias="eventra_refresh_token"),
    settings: Settings = Depends(get_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthTokenResponse:
    """Rotate a refresh token from HttpOnly cookie or JSON payload."""
    raw_token = (payload.refresh_token if payload is not None else None) or refresh_cookie
    if not raw_token:
        raise UnauthorizedError(
            code="INVALID_REFRESH_TOKEN",
            message="Refresh token is missing.",
        )
    tokens = auth_service.refresh(raw_refresh_token=raw_token)
    _set_refresh_cookie(response, tokens.refresh_token, settings)
    return AuthTokenResponse.model_validate(tokens)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(_verify_cookie_csrf_origin)],
)
def logout(
    response: Response,
    payload: LogoutRequest | None = Body(default=None),
    refresh_cookie: str | None = Cookie(default=None, alias="eventra_refresh_token"),
    settings: Settings = Depends(get_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> None:
    """Revoke refresh token session and clear the HttpOnly refresh cookie."""
    raw_token = (payload.refresh_token if payload is not None else None) or refresh_cookie
    if raw_token:
        auth_service.logout(raw_refresh_token=raw_token)
    _clear_refresh_cookie(response, settings)


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    """Return the currently authenticated user's profile."""
    return UserResponse.model_validate(current_user)
