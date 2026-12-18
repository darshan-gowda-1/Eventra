from decimal import Decimal
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from app.core.security import hash_password, verify_password
from app.database import Base, transaction_scope
from app.models import AuditLog, Event, RefreshTokenSession, User
from app.models.enums import BookingStatus, UserRole
from app.seed import build_seed_dataset, seed_database
from app.utils.clock import utc_now
from sqlalchemy import DateTime, Numeric, Uuid


@pytest.mark.unit
def test_metadata_uses_explicit_naming_conventions() -> None:
    """Base.metadata must declare explicit naming conventions for all constraints and indexes."""
    convention = Base.metadata.naming_convention
    assert {"pk", "fk", "uq", "ck", "ix"}.issubset(convention.keys())


@pytest.mark.unit
def test_schema_contains_all_required_tables_types_and_constraints() -> None:
    """All domain tables must exist with UUID PKs, NUMERIC money, TIMESTAMPTZ, and FKs."""
    tables = Base.metadata.tables
    assert {"users", "events", "bookings", "audit_logs", "refresh_token_sessions"}.issubset(
        tables.keys()
    )

    users_table = tables["users"]
    assert isinstance(users_table.c.id.type, Uuid)
    assert isinstance(users_table.c.created_at.type, DateTime)
    assert users_table.c.created_at.type.timezone is True

    events_table = tables["events"]
    assert isinstance(events_table.c.ticket_price.type, Numeric)
    assert events_table.c.ticket_price.type.precision == 10
    assert events_table.c.ticket_price.type.scale == 2
    assert isinstance(events_table.c.start_datetime.type, DateTime)
    assert events_table.c.start_datetime.type.timezone is True

    bookings_table = tables["bookings"]
    assert isinstance(bookings_table.c.unit_price.type, Numeric)
    assert isinstance(bookings_table.c.total_price.type, Numeric)
    fk_ondelete = {fk.target_fullname: fk.ondelete for fk in bookings_table.foreign_keys}
    assert fk_ondelete["users.id"] == "RESTRICT"
    assert fk_ondelete["events.id"] == "RESTRICT"

    assert set(UserRole) == {UserRole.CUSTOMER, UserRole.ADMIN}
    assert set(BookingStatus) == {BookingStatus.CONFIRMED, BookingStatus.CANCELLED}


@pytest.mark.unit
def test_user_email_and_event_code_normalize_on_assignment() -> None:
    """Model validators must normalize user email to lowercase and event_code to uppercase."""
    user = User(
        id=uuid4(),
        full_name="  Priya Nair  ",
        email="  Priya.Nair@Example.COM ",
        password_hash="hashed",
        role=UserRole.CUSTOMER,
    )
    assert user.email == "priya.nair@example.com"
    assert user.full_name == "Priya Nair"

    now = utc_now()
    event = Event(
        id=uuid4(),
        event_code="  tech-conf-2026 ",
        name="Tech Conf",
        description="Annual conf",
        venue="Bengaluru",
        category="Technology",
        start_datetime=now,
        end_datetime=now,
        ticket_price=Decimal("99.50"),
        total_seats=100,
        available_seats=100,
    )
    assert event.event_code == "TECH-CONF-2026"


@pytest.mark.unit
def test_transaction_scope_commits_and_rolls_back() -> None:
    """transaction_scope must commit on success and rollback on unhandled exception."""
    session = MagicMock()

    with transaction_scope(session):
        pass
    session.commit.assert_called_once()
    session.rollback.assert_not_called()

    session.reset_mock()
    with pytest.raises(RuntimeError, match="boom"), transaction_scope(session):
        raise RuntimeError("boom")
    session.commit.assert_not_called()
    session.rollback.assert_called_once()


@pytest.mark.unit
def test_dev_seed_hashes_all_passwords_with_argon2() -> None:
    """Development seed dataset must hash passwords with Argon2id and never store plaintext."""
    users, events = build_seed_dataset()

    assert len(users) >= 2
    assert len(events) >= 3
    roles = {u.role for u in users}
    assert UserRole.ADMIN in roles
    assert UserRole.CUSTOMER in roles

    for user in users:
        assert user.password_hash.startswith("$argon2id$")
        assert "Password" not in user.password_hash

    admin = next(u for u in users if u.role == UserRole.ADMIN)
    assert verify_password("AdminPass!2026", admin.password_hash)
    assert hash_password("Sample!123").startswith("$argon2id$")

    # Verify AuditLog and RefreshTokenSession models can be instantiated cleanly
    audit = AuditLog(
        id=uuid4(),
        actor_user_id=admin.id,
        action="SEED_INIT",
        entity_type="SYSTEM",
        entity_id=None,
        metadata_json={"source": "dev"},
    )
    refresh = RefreshTokenSession(
        id=uuid4(),
        user_id=admin.id,
        token_hash="sha256_hash_placeholder",
        expires_at=utc_now(),
    )
    assert audit.metadata_json == {"source": "dev"}
    assert refresh.revoked_at is None


@pytest.mark.unit
def test_seed_database_blocks_production_and_inserts_idempotently(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """seed_database refuses to run in production and skips already-existing records."""
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "prod-secret-key-at-least-32-bytes-long!")
    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="production"):
            seed_database(MagicMock())
    finally:
        monkeypatch.setenv("APP_ENV", "test")
        get_settings.cache_clear()

    mock_session = MagicMock()
    mock_session.scalar.return_value = None
    counts = seed_database(mock_session)
    assert counts["users"] >= 2
    assert counts["events"] >= 3
    mock_session.commit.assert_called_once()
