from collections.abc import Generator
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowRateLimiter, get_auth_rate_limiter
from app.core.security import create_access_token, hash_password, hash_refresh_token
from app.dependencies.auth import get_current_user, require_admin
from app.dependencies.services import get_auth_service
from app.main import create_app
from app.models import AuditLog, RefreshTokenSession, User
from app.models.enums import UserRole
from app.services.auth_service import AuthService
from app.utils.clock import utc_now
from fastapi import APIRouter, Depends
from fastapi.testclient import TestClient


class InMemoryUnitOfWork:
    """In-memory transactional unit-of-work test double implementing TransactionProtocol."""

    def __init__(self) -> None:
        self.committed = False
        self.rolled_back = False

    def __enter__(self) -> "InMemoryUnitOfWork":
        return self

    def __exit__(self, exc_type: Any, _exc: Any, _tb: Any) -> None:
        if exc_type is not None:
            self.rolled_back = True
        else:
            self.committed = True


class InMemoryUserRepo:
    def __init__(self) -> None:
        self.by_id: dict[UUID, User] = {}
        self.by_email: dict[str, User] = {}

    def get_by_id(self, user_id: UUID) -> User | None:
        return self.by_id.get(user_id)

    def get_by_email(self, email: str) -> User | None:
        return self.by_email.get(email.strip().lower())

    def add(self, user: User) -> None:
        if user.created_at is None:
            user.created_at = utc_now()
        if user.updated_at is None:
            user.updated_at = utc_now()
        self.by_id[user.id] = user
        self.by_email[user.email] = user


class InMemoryRefreshTokenRepo:
    def __init__(self) -> None:
        self.by_hash: dict[str, RefreshTokenSession] = {}

    def add(self, session_record: RefreshTokenSession) -> None:
        self.by_hash[session_record.token_hash] = session_record

    def get_by_token_hash(self, token_hash: str) -> RefreshTokenSession | None:
        return self.by_hash.get(token_hash)

    def revoke(self, session_record: RefreshTokenSession, revoked_at: datetime) -> None:
        session_record.revoked_at = revoked_at

    def revoke_all_for_user(self, user_id: UUID, revoked_at: datetime) -> None:
        for record in self.by_hash.values():
            if record.user_id == user_id and record.revoked_at is None:
                record.revoked_at = revoked_at


class InMemoryAuditLogRepo:
    def __init__(self) -> None:
        self.entries: list[AuditLog] = []

    def add(self, entry: AuditLog) -> None:
        self.entries.append(entry)


@pytest.fixture()
def auth_test_ctx() -> Generator[dict[str, Any], None, None]:
    settings = Settings(
        app_env="test",
        jwt_secret_key="test-jwt-secret-at-least-32-characters-long!",
        access_token_expire_minutes=15,
        refresh_token_expire_days=7,
        auth_rate_limit_requests=10,
        auth_rate_limit_window_seconds=60,
    )
    user_repo = InMemoryUserRepo()
    refresh_repo = InMemoryRefreshTokenRepo()
    audit_repo = InMemoryAuditLogRepo()
    rate_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=60)

    def build_service() -> AuthService:
        return AuthService(
            user_repo=user_repo,
            refresh_token_repo=refresh_repo,
            audit_repo=audit_repo,
            uow_factory=InMemoryUnitOfWork,
            settings=settings,
            clock=utc_now,
        )

    app = create_app(settings_override=settings)

    # Mount a test-only admin endpoint to verify RBAC dependencies end-to-end
    probe_router = APIRouter()

    @probe_router.get("/api/test-admin-only")
    def admin_only_probe(admin: User = Depends(require_admin)) -> dict[str, str]:
        return {"admin_id": str(admin.id), "role": admin.role.value}

    app.include_router(probe_router)

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_auth_service] = build_service
    app.dependency_overrides[get_auth_rate_limiter] = lambda: rate_limiter
    # Ensure get_current_user resolves users from our in-memory repo via get_auth_service
    app.dependency_overrides[get_current_user] = app.dependency_overrides.get(get_current_user)  # type: ignore[assignment]
    del app.dependency_overrides[get_current_user]

    with TestClient(app) as client:
        yield {
            "client": client,
            "settings": settings,
            "user_repo": user_repo,
            "refresh_repo": refresh_repo,
            "audit_repo": audit_repo,
            "rate_limiter": rate_limiter,
        }


@pytest.mark.integration
def test_register_success_normalizes_email_and_defaults_customer(
    auth_test_ctx: dict[str, Any],
) -> None:
    client: TestClient = auth_test_ctx["client"]
    user_repo: InMemoryUserRepo = auth_test_ctx["user_repo"]

    response = client.post(
        "/api/auth/register",
        json={
            "full_name": "  Aarav Mehta  ",
            "email": "  Aarav.Mehta@Example.COM ",
            "password": "StrongPassword!2026",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "aarav.mehta@example.com"
    assert body["full_name"] == "Aarav Mehta"
    assert body["role"] == "CUSTOMER"
    assert "password_hash" not in body
    assert "password" not in body

    stored = user_repo.get_by_email("aarav.mehta@example.com")
    assert stored is not None
    assert stored.password_hash.startswith("$argon2id$")


@pytest.mark.integration
def test_register_duplicate_email_returns_409(auth_test_ctx: dict[str, Any]) -> None:
    client: TestClient = auth_test_ctx["client"]

    payload = {
        "full_name": "Diya Kulkarni",
        "email": "diya@example.com",
        "password": "StrongPassword!2026",
    }
    first = client.post("/api/auth/register", json=payload)
    assert first.status_code == 201

    second = client.post(
        "/api/auth/register",
        json={
            "full_name": "Diya K",
            "email": "DIYA@example.com",
            "password": "StrongPassword!2026",
        },
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "EMAIL_ALREADY_EXISTS"


@pytest.mark.integration
def test_register_rejects_invalid_email(auth_test_ctx: dict[str, Any]) -> None:
    client: TestClient = auth_test_ctx["client"]

    response = client.post(
        "/api/auth/register",
        json={
            "full_name": "Invalid Email User",
            "email": "not-an-email",
            "password": "StrongPassword!2026",
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.integration
@pytest.mark.parametrize(
    "weak_password",
    [
        "short1!",
        "alllowercase123!",
        "ALLUPPERCASE123!",
        "NoDigitsHere!Aa",
        "NoSpecialChars123",
    ],
)
def test_register_rejects_weak_passwords(
    auth_test_ctx: dict[str, Any],
    weak_password: str,
) -> None:
    client: TestClient = auth_test_ctx["client"]

    response = client.post(
        "/api/auth/register",
        json={
            "full_name": "Weak Pass User",
            "email": "weak@example.com",
            "password": weak_password,
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.integration
def test_public_registration_cannot_assign_admin_role(auth_test_ctx: dict[str, Any]) -> None:
    client: TestClient = auth_test_ctx["client"]

    response = client.post(
        "/api/auth/register",
        json={
            "full_name": "Attacker",
            "email": "attacker@example.com",
            "password": "StrongPassword!2026",
            "role": "ADMIN",
        },
    )
    assert response.status_code == 422
    assert auth_test_ctx["user_repo"].get_by_email("attacker@example.com") is None


@pytest.mark.integration
def test_login_success_and_stores_hashed_refresh_token(auth_test_ctx: dict[str, Any]) -> None:
    client: TestClient = auth_test_ctx["client"]
    refresh_repo: InMemoryRefreshTokenRepo = auth_test_ctx["refresh_repo"]

    client.post(
        "/api/auth/register",
        json={
            "full_name": "Login User",
            "email": "login@example.com",
            "password": "StrongPassword!2026",
        },
    )

    response = client.post(
        "/api/auth/login",
        json={"email": "LOGIN@example.com", "password": "StrongPassword!2026"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 900
    assert body["access_token"]
    assert "refresh_token" not in body
    assert body["user"]["email"] == "login@example.com"
    assert body["user"]["role"] == "CUSTOMER"

    raw_refresh = response.cookies.get("eventra_refresh_token")
    assert raw_refresh
    assert raw_refresh not in refresh_repo.by_hash
    assert hash_refresh_token(raw_refresh) in refresh_repo.by_hash


@pytest.mark.integration
def test_login_incorrect_password_matches_unknown_email_error(
    auth_test_ctx: dict[str, Any],
) -> None:
    client: TestClient = auth_test_ctx["client"]

    client.post(
        "/api/auth/register",
        json={
            "full_name": "Known User",
            "email": "known@example.com",
            "password": "StrongPassword!2026",
        },
    )

    wrong_pw = client.post(
        "/api/auth/login",
        json={"email": "known@example.com", "password": "WrongPassword!2026"},
    )
    unknown_email = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword!2026"},
    )

    assert wrong_pw.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_pw.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert unknown_email.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert wrong_pw.json()["error"]["message"] == unknown_email.json()["error"]["message"]


@pytest.mark.integration
def test_me_requires_valid_token_and_rejects_missing_expired_or_tampered(
    auth_test_ctx: dict[str, Any],
) -> None:
    client: TestClient = auth_test_ctx["client"]
    settings: Settings = auth_test_ctx["settings"]
    user_repo: InMemoryUserRepo = auth_test_ctx["user_repo"]

    # Missing token
    missing = client.get("/api/auth/me")
    assert missing.status_code == 401

    # Expired token
    user = User(
        id=uuid4(),
        full_name="Token User",
        email="token@example.com",
        password_hash=hash_password("StrongPassword!2026"),
        role=UserRole.CUSTOMER,
    )
    user_repo.add(user)

    expired_token = create_access_token(
        user_id=user.id,
        role=user.role,
        settings=settings,
        now=utc_now() - timedelta(hours=2),
    )
    expired = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
    assert expired.status_code == 401
    assert expired.json()["error"]["code"] == "TOKEN_EXPIRED"

    # Invalid signature
    tampered = client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"})
    assert tampered.status_code == 401
    assert tampered.json()["error"]["code"] == "INVALID_TOKEN"

    # Valid token
    valid_token = create_access_token(user_id=user.id, role=user.role, settings=settings)
    ok = client.get("/api/auth/me", headers={"Authorization": f"Bearer {valid_token}"})
    assert ok.status_code == 200
    assert ok.json()["email"] == "token@example.com"


@pytest.mark.integration
def test_rbac_customer_forbidden_and_admin_allowed(auth_test_ctx: dict[str, Any]) -> None:
    client: TestClient = auth_test_ctx["client"]
    settings: Settings = auth_test_ctx["settings"]
    user_repo: InMemoryUserRepo = auth_test_ctx["user_repo"]

    customer = User(
        id=uuid4(),
        full_name="Regular Customer",
        email="cust@example.com",
        password_hash=hash_password("StrongPassword!2026"),
        role=UserRole.CUSTOMER,
    )
    admin = User(
        id=uuid4(),
        full_name="Platform Admin",
        email="admin@example.com",
        password_hash=hash_password("StrongPassword!2026"),
        role=UserRole.ADMIN,
    )
    user_repo.add(customer)
    user_repo.add(admin)

    cust_token = create_access_token(user_id=customer.id, role=customer.role, settings=settings)
    admin_token = create_access_token(user_id=admin.id, role=admin.role, settings=settings)

    denied = client.get(
        "/api/test-admin-only",
        headers={"Authorization": f"Bearer {cust_token}"},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "ADMIN_REQUIRED"

    allowed = client.get(
        "/api/test-admin-only",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert allowed.status_code == 200
    assert allowed.json()["role"] == "ADMIN"


@pytest.mark.integration
def test_refresh_rotation_and_revoked_refresh_token_rejection(
    auth_test_ctx: dict[str, Any],
) -> None:
    client: TestClient = auth_test_ctx["client"]

    client.post(
        "/api/auth/register",
        json={
            "full_name": "Session User",
            "email": "session@example.com",
            "password": "StrongPassword!2026",
        },
    )
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "session@example.com", "password": "StrongPassword!2026"},
    )
    initial_refresh = login_resp.cookies.get("eventra_refresh_token")
    assert initial_refresh

    # Rotate refresh token
    refresh_resp = client.post("/api/auth/refresh")
    assert refresh_resp.status_code == 200
    assert "refresh_token" not in refresh_resp.json()
    rotated_refresh = refresh_resp.cookies.get("eventra_refresh_token")
    assert rotated_refresh
    assert rotated_refresh != initial_refresh

    # Old rotated refresh token must be rejected
    replay_old = client.post("/api/auth/refresh", json={"refresh_token": initial_refresh})
    assert replay_old.status_code == 401
    assert replay_old.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"

    # Reuse detection also revoked the active rotated session
    replay_rotated = client.post("/api/auth/refresh", json={"refresh_token": rotated_refresh})
    assert replay_rotated.status_code == 401

    # Fresh login -> explicit logout revokes refresh token
    login_again = client.post(
        "/api/auth/login",
        json={"email": "session@example.com", "password": "StrongPassword!2026"},
    )
    active_refresh = login_again.cookies.get("eventra_refresh_token")
    assert active_refresh
    logout_resp = client.post("/api/auth/logout")
    assert logout_resp.status_code == 204

    after_logout = client.post("/api/auth/refresh", json={"refresh_token": active_refresh})
    assert after_logout.status_code == 401


@pytest.mark.integration
def test_auth_endpoints_enforce_rate_limiting(auth_test_ctx: dict[str, Any]) -> None:
    client: TestClient = auth_test_ctx["client"]
    auth_test_ctx["rate_limiter"].max_requests = 3

    for _ in range(3):
        r = client.post(
            "/api/auth/login",
            json={"email": "nobody@example.com", "password": "WrongPassword!2026"},
        )
        assert r.status_code == 401

    blocked = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword!2026"},
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"


@pytest.mark.integration
def test_auth_logs_never_contain_passwords_or_tokens(
    auth_test_ctx: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    client: TestClient = auth_test_ctx["client"]
    secret_pw = "UltraSecretPass!2026"

    with caplog.at_level("INFO"):
        reg = client.post(
            "/api/auth/register",
            json={
                "full_name": "Log Audit User",
                "email": "logaudit@example.com",
                "password": secret_pw,
            },
        )
        assert reg.status_code == 201
        login_resp = client.post(
            "/api/auth/login",
            json={"email": "logaudit@example.com", "password": secret_pw},
        )
        assert login_resp.status_code == 200

    combined_logs = "\n".join(record.getMessage() for record in caplog.records)
    assert secret_pw not in combined_logs
    assert login_resp.json()["access_token"] not in combined_logs
    assert "refresh_token" not in login_resp.json()


@pytest.mark.integration
def test_login_sets_httponly_refresh_cookie_and_refresh_logout_use_cookie(
    auth_test_ctx: dict[str, Any],
) -> None:
    client: TestClient = auth_test_ctx["client"]

    client.post(
        "/api/auth/register",
        json={
            "full_name": "Cookie User",
            "email": "cookie@example.com",
            "password": "StrongPassword!2026",
        },
    )
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "cookie@example.com", "password": "StrongPassword!2026"},
    )
    assert login_resp.status_code == 200
    assert "refresh_token" not in login_resp.json()
    set_cookie = login_resp.headers.get("set-cookie", "")
    assert "eventra_refresh_token=" in set_cookie
    assert "HttpOnly" in set_cookie

    # Refresh using cookie alone (no JSON body)
    refreshed = client.post("/api/auth/refresh")
    assert refreshed.status_code == 200
    assert refreshed.json()["access_token"]
    assert "refresh_token" not in refreshed.json()

    # Logout using cookie alone clears cookie and revokes session
    logged_out = client.post("/api/auth/logout")
    assert logged_out.status_code == 204
    after = client.post("/api/auth/refresh")
    assert after.status_code == 401
