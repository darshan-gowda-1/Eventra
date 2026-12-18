from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_dummy_password,
    verify_password,
)
from app.exceptions.domain import ConflictError, UnauthorizedError
from app.models.audit_log import AuditLog
from app.models.enums import UserRole
from app.models.refresh_token_session import RefreshTokenSession
from app.models.user import User
from app.repositories.audit_log_repo import AuditLogRepositoryProtocol
from app.repositories.refresh_token_repo import RefreshTokenRepositoryProtocol
from app.repositories.user_repo import UserRepositoryProtocol
from app.schemas.auth import TokenResponse, UserResponse

logger = get_logger(__name__)

UnitOfWorkFactory = Callable[[], AbstractContextManager[Any]]


class AuthService:
    """Domain service handling user registration, authentication, and token lifecycle."""

    def __init__(
        self,
        user_repo: UserRepositoryProtocol,
        refresh_token_repo: RefreshTokenRepositoryProtocol,
        audit_repo: AuditLogRepositoryProtocol,
        uow_factory: UnitOfWorkFactory,
        settings: Settings,
        clock: Callable[[], datetime],
    ) -> None:
        self._user_repo = user_repo
        self._refresh_repo = refresh_token_repo
        self._audit_repo = audit_repo
        self._uow_factory = uow_factory
        self._settings = settings
        self._clock = clock

    def register(self, full_name: str, email: str, password: str) -> User:
        """Register a new customer account with Argon2id password hashing."""
        normalized_email = email.strip().lower()
        normalized_name = full_name.strip()
        now = self._clock()

        try:
            with self._uow_factory():
                existing = self._user_repo.get_by_email(normalized_email)
                if existing is not None:
                    raise ConflictError(
                        code="EMAIL_ALREADY_EXISTS",
                        message="An account with this email already exists.",
                    )

                user = User(
                    id=uuid4(),
                    full_name=normalized_name,
                    email=normalized_email,
                    password_hash=hash_password(password),
                    role=UserRole.CUSTOMER,
                    created_at=now,
                    updated_at=now,
                )
                self._user_repo.add(user)
                self._audit_repo.add(
                    AuditLog(
                        id=uuid4(),
                        actor_user_id=user.id,
                        action="USER_REGISTERED",
                        entity_type="USER",
                        entity_id=user.id,
                        metadata_json={"role": UserRole.CUSTOMER.value},
                        created_at=now,
                    )
                )
        except IntegrityError as exc:
            raise ConflictError(
                code="EMAIL_ALREADY_EXISTS",
                message="An account with this email already exists.",
            ) from exc

        logger.info("Registered new user account user_id=%s", user.id)
        return user

    def login(self, email: str, password: str) -> TokenResponse:
        """Authenticate credentials and issue JWT access + hashed refresh token session."""
        normalized_email = email.strip().lower()
        user = self._user_repo.get_by_email(normalized_email)
        if user is None:
            verify_dummy_password(password)
            raise UnauthorizedError(
                code="INVALID_CREDENTIALS",
                message="Invalid email or password.",
            )

        if not verify_password(password, user.password_hash):
            raise UnauthorizedError(
                code="INVALID_CREDENTIALS",
                message="Invalid email or password.",
            )

        now = self._clock()
        raw_refresh = generate_refresh_token()
        access_token = create_access_token(
            user_id=user.id,
            role=user.role,
            settings=self._settings,
            now=now,
        )

        with self._uow_factory():
            self._refresh_repo.add(
                RefreshTokenSession(
                    id=uuid4(),
                    user_id=user.id,
                    token_hash=hash_refresh_token(raw_refresh),
                    expires_at=now + timedelta(days=self._settings.refresh_token_expire_days),
                    revoked_at=None,
                    created_at=now,
                )
            )
            self._audit_repo.add(
                AuditLog(
                    id=uuid4(),
                    actor_user_id=user.id,
                    action="USER_LOGIN",
                    entity_type="USER",
                    entity_id=user.id,
                    metadata_json={},
                    created_at=now,
                )
            )

        logger.info("Issued authentication session for user_id=%s", user.id)
        return TokenResponse(
            access_token=access_token,
            refresh_token=raw_refresh,
            token_type="bearer",
            expires_in=self._settings.access_token_expire_minutes * 60,
            user=UserResponse.model_validate(user),
        )

    def refresh(self, raw_refresh_token: str) -> TokenResponse:
        """Rotate an active refresh token session and detect revoked-token replay."""
        now = self._clock()
        token_hash = hash_refresh_token(raw_refresh_token)
        existing = self._refresh_repo.get_by_token_hash(token_hash)

        if existing is None:
            raise UnauthorizedError(
                code="INVALID_REFRESH_TOKEN",
                message="Refresh token is invalid or expired.",
            )

        if existing.revoked_at is not None:
            with self._uow_factory():
                self._refresh_repo.revoke_all_for_user(existing.user_id, revoked_at=now)
                self._audit_repo.add(
                    AuditLog(
                        id=uuid4(),
                        actor_user_id=existing.user_id,
                        action="REFRESH_TOKEN_REUSE_DETECTED",
                        entity_type="USER",
                        entity_id=existing.user_id,
                        metadata_json={"revoked_session_id": str(existing.id)},
                        created_at=now,
                    )
                )
            raise UnauthorizedError(
                code="INVALID_REFRESH_TOKEN",
                message="Refresh token has been revoked.",
            )

        if existing.expires_at <= now:
            raise UnauthorizedError(
                code="INVALID_REFRESH_TOKEN",
                message="Refresh token is invalid or expired.",
            )

        user = self._user_repo.get_by_id(existing.user_id)
        if user is None:
            raise UnauthorizedError(
                code="INVALID_REFRESH_TOKEN",
                message="Refresh token is invalid.",
            )

        new_raw_refresh = generate_refresh_token()
        new_access_token = create_access_token(
            user_id=user.id,
            role=user.role,
            settings=self._settings,
            now=now,
        )

        with self._uow_factory():
            self._refresh_repo.revoke(existing, revoked_at=now)
            self._refresh_repo.add(
                RefreshTokenSession(
                    id=uuid4(),
                    user_id=user.id,
                    token_hash=hash_refresh_token(new_raw_refresh),
                    expires_at=now + timedelta(days=self._settings.refresh_token_expire_days),
                    revoked_at=None,
                    created_at=now,
                )
            )
            self._audit_repo.add(
                AuditLog(
                    id=uuid4(),
                    actor_user_id=user.id,
                    action="TOKEN_REFRESHED",
                    entity_type="REFRESH_TOKEN_SESSION",
                    entity_id=existing.id,
                    metadata_json={},
                    created_at=now,
                )
            )

        return TokenResponse(
            access_token=new_access_token,
            refresh_token=new_raw_refresh,
            token_type="bearer",
            expires_in=self._settings.access_token_expire_minutes * 60,
            user=UserResponse.model_validate(user),
        )

    def logout(self, raw_refresh_token: str) -> None:
        """Revoke the given refresh token session if present and active."""
        now = self._clock()
        token_hash = hash_refresh_token(raw_refresh_token)
        existing = self._refresh_repo.get_by_token_hash(token_hash)
        if existing is None or existing.revoked_at is not None:
            return

        with self._uow_factory():
            self._refresh_repo.revoke(existing, revoked_at=now)
            self._audit_repo.add(
                AuditLog(
                    id=uuid4(),
                    actor_user_id=existing.user_id,
                    action="USER_LOGOUT",
                    entity_type="REFRESH_TOKEN_SESSION",
                    entity_id=existing.id,
                    metadata_json={},
                    created_at=now,
                )
            )

    def get_user_by_id(self, user_id: UUID) -> User | None:
        """Fetch a user entity by UUID."""
        return self._user_repo.get_by_id(user_id)
