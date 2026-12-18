from datetime import timedelta
from uuid import uuid4

import pytest
from app.core.config import Settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.exceptions.domain import UnauthorizedError
from app.models.enums import UserRole
from app.utils.clock import utc_now


@pytest.mark.unit
def test_access_token_roundtrip_and_expiry() -> None:
    settings = Settings(
        app_env="test",
        jwt_secret_key="test-secret-key-at-least-32-bytes-long!!",
        access_token_expire_minutes=15,
    )
    user_id = uuid4()
    now = utc_now()

    token = create_access_token(
        user_id=user_id,
        role=UserRole.CUSTOMER,
        settings=settings,
        now=now,
    )
    claims = decode_access_token(token, settings=settings, now=now)

    assert claims.sub == user_id
    assert claims.role == UserRole.CUSTOMER

    expired_now = now + timedelta(minutes=16)
    with pytest.raises(UnauthorizedError) as exc_info:
        decode_access_token(token, settings=settings, now=expired_now)
    assert exc_info.value.code == "TOKEN_EXPIRED"


@pytest.mark.unit
def test_access_token_rejects_invalid_signature() -> None:
    signer_settings = Settings(
        app_env="test",
        jwt_secret_key="signer-secret-key-at-least-32-bytes-long",
    )
    verifier_settings = Settings(
        app_env="test",
        jwt_secret_key="different-secret-key-at-least-32-bytes",
    )

    token = create_access_token(
        user_id=uuid4(),
        role=UserRole.ADMIN,
        settings=signer_settings,
    )

    with pytest.raises(UnauthorizedError) as exc_info:
        decode_access_token(token, settings=verifier_settings)
    assert exc_info.value.code == "INVALID_TOKEN"


@pytest.mark.unit
def test_refresh_token_generation_and_hashing() -> None:
    raw = generate_refresh_token()
    hashed = hash_refresh_token(raw)

    assert len(raw) >= 40
    assert hashed != raw
    assert len(hashed) == 64
    assert hash_refresh_token(raw) == hashed


@pytest.mark.unit
def test_production_settings_rejects_default_jwt_secret() -> None:
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(app_env="production", jwt_secret_key="change_me_dev_only")


@pytest.mark.unit
def test_sliding_window_rate_limiter_blocks_excess_requests() -> None:
    current = 1000.0
    limiter = SlidingWindowRateLimiter(
        max_requests=2,
        window_seconds=60,
        time_fn=lambda: current,
    )

    assert limiter.allow("10.0.0.1") is True
    assert limiter.allow("10.0.0.1") is True
    assert limiter.allow("10.0.0.1") is False
    assert limiter.allow("10.0.0.2") is True

    current += 61.0
    assert limiter.allow("10.0.0.1") is True


@pytest.mark.unit
def test_password_hash_is_never_plaintext() -> None:
    hashed = hash_password("StrongPass!2026")
    assert hashed.startswith("$argon2id$")
    assert verify_password("StrongPass!2026", hashed) is True
    assert verify_password("WrongPass!2026", hashed) is False
