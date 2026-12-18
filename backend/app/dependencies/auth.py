from collections.abc import Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.security import decode_access_token
from app.dependencies.services import get_auth_service
from app.exceptions.domain import ForbiddenError, UnauthorizedError
from app.models.enums import UserRole
from app.models.user import User
from app.services.auth_service import AuthService

_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    settings: Settings = Depends(get_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> User:
    """Validate Bearer JWT and return the authenticated User entity."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError(
            code="AUTHENTICATION_REQUIRED",
            message="Missing or invalid Bearer authentication token.",
        )

    claims = decode_access_token(credentials.credentials, settings=settings)
    user = auth_service.get_user_by_id(claims.sub)
    if user is None:
        raise UnauthorizedError(
            code="AUTHENTICATION_REQUIRED",
            message="Authenticated user account no longer exists.",
        )
    return user


def require_roles(*allowed_roles: UserRole) -> Callable[[User], User]:
    """Build a FastAPI dependency enforcing role-based access control."""

    def _role_guard(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise ForbiddenError(
                code="ADMIN_REQUIRED" if UserRole.ADMIN in allowed_roles else "FORBIDDEN",
                message="You do not have permission to access this resource.",
            )
        return current_user

    return _role_guard


require_admin = require_roles(UserRole.ADMIN)
