import os
from collections.abc import Generator
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from app.core.config import get_settings
from app.core.security import hash_password
from app.database import transaction_scope
from app.models import Booking, Event, User
from app.models.enums import BookingStatus, UserRole
from app.utils.clock import utc_now
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker


@pytest.fixture(scope="module")
def pg_session_factory() -> Generator[sessionmaker[Session], None, None]:
    """Connect strictly to PostgreSQL (never SQLite) for database constraint verification."""
    db_url = os.getenv("TEST_DATABASE_URL") or get_settings().database_url
    assert db_url.startswith("postgresql"), "Integration tests require a PostgreSQL database URL"

    engine = create_engine(db_url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        engine.dispose()
        pytest.fail(f"PostgreSQL server is required for integration tests: {exc}")

    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    yield factory
    engine.dispose()


@pytest.fixture()
def pg_session(pg_session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    """Provide an isolated PostgreSQL session that rolls back after each test."""
    engine = pg_session_factory.kw["bind"]
    connection = engine.connect()
    outer_tx = connection.begin()
    session = Session(
        bind=connection,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    try:
        yield session
    finally:
        session.close()
        if outer_tx.is_active:
            outer_tx.rollback()
        connection.close()


def _make_user(email: str = "customer@example.com", role: UserRole = UserRole.CUSTOMER) -> User:
    return User(
        id=uuid4(),
        full_name="Test User",
        email=email,
        password_hash=hash_password("SecurePass!2026"),
        role=role,
    )


def _make_event(
    event_code: str = "EVT-2026-01",
    ticket_price: Decimal = Decimal("49.99"),
    total_seats: int = 100,
    available_seats: int = 100,
) -> Event:
    start = utc_now() + timedelta(days=7)
    return Event(
        id=uuid4(),
        event_code=event_code,
        name="Craft Summit",
        description="Engineering conference",
        venue="Bengaluru",
        category="Technology",
        start_datetime=start,
        end_datetime=start + timedelta(hours=6),
        ticket_price=ticket_price,
        total_seats=total_seats,
        available_seats=available_seats,
    )


@pytest.mark.integration
def test_unique_user_email_constraint(pg_session: Session) -> None:
    pg_session.add(_make_user(email="Dup@Example.com"))
    pg_session.flush()

    pg_session.add(_make_user(email="dup@example.com"))
    with pytest.raises(IntegrityError):
        pg_session.flush()


@pytest.mark.integration
def test_unique_event_code_constraint(pg_session: Session) -> None:
    pg_session.add(_make_event(event_code="summit-2026"))
    pg_session.flush()

    pg_session.add(_make_event(event_code="SUMMIT-2026"))
    with pytest.raises(IntegrityError):
        pg_session.flush()


@pytest.mark.integration
def test_valid_and_invalid_event_capacity_constraints(pg_session: Session) -> None:
    valid_event = _make_event(event_code="CAP-OK", total_seats=50, available_seats=50)
    pg_session.add(valid_event)
    pg_session.flush()

    negative_avail = _make_event(event_code="CAP-NEG", total_seats=50, available_seats=-1)
    pg_session.add(negative_avail)
    with pytest.raises(IntegrityError):
        pg_session.flush()
    pg_session.rollback()

    over_total = _make_event(event_code="CAP-OVER", total_seats=50, available_seats=51)
    pg_session.add(over_total)
    with pytest.raises(IntegrityError):
        pg_session.flush()


@pytest.mark.integration
def test_invalid_ticket_price_rejected(pg_session: Session) -> None:
    bad_price_event = _make_event(event_code="PRICE-NEG", ticket_price=Decimal("-1.00"))
    pg_session.add(bad_price_event)
    with pytest.raises(IntegrityError):
        pg_session.flush()


@pytest.mark.integration
def test_invalid_ticket_quantity_rejected(pg_session: Session) -> None:
    user = _make_user(email="qty@example.com")
    event = _make_event(event_code="QTY-EVT")
    pg_session.add_all([user, event])
    pg_session.flush()

    bad_booking = Booking(
        id=uuid4(),
        booking_reference="BK-INVALID-QTY",
        user_id=user.id,
        event_id=event.id,
        ticket_quantity=0,
        unit_price=event.ticket_price,
        total_price=Decimal("0.00"),
        status=BookingStatus.CONFIRMED,
    )
    pg_session.add(bad_booking)
    with pytest.raises(IntegrityError):
        pg_session.flush()


@pytest.mark.integration
def test_foreign_key_integrity_and_restrict_deletion(pg_session: Session) -> None:
    orphan_booking = Booking(
        id=uuid4(),
        booking_reference="BK-ORPHAN-01",
        user_id=uuid4(),
        event_id=uuid4(),
        ticket_quantity=2,
        unit_price=Decimal("25.00"),
        total_price=Decimal("50.00"),
        status=BookingStatus.CONFIRMED,
    )
    pg_session.add(orphan_booking)
    with pytest.raises(IntegrityError):
        pg_session.flush()
    pg_session.rollback()

    user = _make_user(email="fk@example.com")
    event = _make_event(event_code="FK-EVT")
    pg_session.add_all([user, event])
    pg_session.flush()

    booking = Booking(
        id=uuid4(),
        booking_reference="BK-RESTRICT-01",
        user_id=user.id,
        event_id=event.id,
        ticket_quantity=1,
        unit_price=event.ticket_price,
        total_price=event.ticket_price,
        status=BookingStatus.CONFIRMED,
    )
    pg_session.add(booking)
    pg_session.flush()

    pg_session.delete(event)
    with pytest.raises(IntegrityError):
        pg_session.flush()


@pytest.mark.integration
def test_booking_price_snapshot_preserved_when_event_price_changes(pg_session: Session) -> None:
    user = _make_user(email="snapshot@example.com")
    event = _make_event(event_code="SNAP-EVT", ticket_price=Decimal("100.00"))
    pg_session.add_all([user, event])
    pg_session.flush()

    booking = Booking(
        id=uuid4(),
        booking_reference="BK-SNAP-01",
        user_id=user.id,
        event_id=event.id,
        ticket_quantity=3,
        unit_price=event.ticket_price,
        total_price=Decimal("300.00"),
        status=BookingStatus.CONFIRMED,
    )
    pg_session.add(booking)
    pg_session.flush()

    event.ticket_price = Decimal("175.00")
    pg_session.flush()
    pg_session.refresh(booking)

    assert booking.unit_price == Decimal("100.00")
    assert booking.total_price == Decimal("300.00")


@pytest.mark.integration
def test_database_transaction_rollback_reverts_insert(
    pg_session_factory: sessionmaker[Session],
) -> None:
    unique_email = f"rollback-{uuid4().hex[:8]}@example.com"
    session = pg_session_factory()
    try:
        with pytest.raises(RuntimeError, match="force rollback"), transaction_scope(session):
            session.add(_make_user(email=unique_email))
            session.flush()
            raise RuntimeError("force rollback")

        found = session.query(User).filter_by(email=unique_email).one_or_none()
        assert found is None
    finally:
        session.close()
