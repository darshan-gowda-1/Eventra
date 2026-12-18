import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
from jwt import ExpiredSignatureError, InvalidTokenError
from pwdlib import PasswordHash

from app.core.config import Settings
from app.exceptions.domain import UnauthorizedError
from app.models.enums import UserRole
from app.utils.clock import utc_now

_password_hasher = PasswordHash.recommended()
_DUMMY_PASSWORD_HASH = _password_hasher.hash("ConstantTime!Dummy2026")


@dataclass(frozen=True)
class AccessTokenClaims:
    """Validated claims extracted from a JWT access token."""

    sub: UUID
    role: UserRole
    jti: str
    iat: datetime
    exp: datetime


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    return _password_hasher.verify(plain_password, password_hash)


def verify_dummy_password(plain_password: str) -> None:
    """Perform a constant-work Argon2id verification when no user record exists."""
    _password_hasher.verify(plain_password, _DUMMY_PASSWORD_HASH)


def create_access_token(
    user_id: UUID,
    role: UserRole,
    settings: Settings,
    now: datetime | None = None,
) -> str:
    """Create a signed JWT access token with minimal identity and role claims."""
    issued_at = now or utc_now()
    expires_at = issued_at + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": str(user_id),
        "role": role.value,
        "type": "access",
        "iat": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": str(uuid4()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(
    token: str,
    settings: Settings,
    now: datetime | None = None,
) -> AccessTokenClaims:
    """Decode and validate a JWT access token, checking signature and expiration."""
    reference_now = now or utc_now()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "role", "type", "iat", "exp", "jti"], "verify_exp": False},
        )
    except ExpiredSignatureError as exc:
        raise UnauthorizedError(code="TOKEN_EXPIRED", message="Access token has expired.") from exc
    except InvalidTokenError as exc:
        raise UnauthorizedError(code="INVALID_TOKEN", message="Access token is invalid.") from exc

    if payload.get("type") != "access":
        raise UnauthorizedError(code="INVALID_TOKEN", message="Invalid token type.")

    try:
        exp_ts = int(payload["exp"])
        iat_ts = int(payload["iat"])
        sub_uuid = UUID(str(payload["sub"]))
        role = UserRole(str(payload["role"]))
        jti = str(payload["jti"])
    except (ValueError, TypeError, KeyError) as exc:
        raise UnauthorizedError(code="INVALID_TOKEN", message="Malformed token claims.") from exc

    exp_dt = datetime.fromtimestamp(exp_ts, tz=UTC)
    if exp_dt <= reference_now:
        raise UnauthorizedError(code="TOKEN_EXPIRED", message="Access token has expired.")

    return AccessTokenClaims(
        sub=sub_uuid,
        role=role,
        jti=jti,
        iat=datetime.fromtimestamp(iat_ts, tz=UTC),
        exp=exp_dt,
    )


def generate_refresh_token() -> str:
    """Generate a high-entropy URL-safe opaque refresh token."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    """Compute a deterministic SHA-256 hex digest for storing refresh tokens safely."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
