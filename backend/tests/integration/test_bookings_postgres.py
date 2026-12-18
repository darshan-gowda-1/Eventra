from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import pytest
from app.core.config import get_settings
from app.core.security import hash_password
from app.database import transaction_scope
from app.exceptions.domain import ConflictError
from app.models import Booking, Event, User
from app.models.enums import BookingStatus, UserRole
from app.repositories.audit_log_repo import SqlAlchemyAuditLogRepository
from app.repositories.booking_repo import SqlAlchemyBookingRepository
from app.repositories.event_repo import SqlAlchemyEventRepository
from app.services.booking_service import BookingService
from app.utils.clock import utc_now
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker


@pytest.mark.postgres
@pytest.mark.parametrize("available", [1, 5])
def test_concurrent_bookings_competing_for_final_seat_against_postgres(available: int) -> None:
    """Use independent PostgreSQL sessions + Barrier to verify zero overselling."""
    settings = get_settings()
    engine = create_engine(settings.database_url, pool_size=15, max_overflow=5, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        engine.dispose()
        pytest.fail(f"PostgreSQL server is required for concurrency tests: {exc}")

    session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    now = utc_now()
    event_id = uuid4()
    user_ids = [uuid4() for _ in range(8)]

    setup_session = session_factory()
    try:
        with transaction_scope(setup_session):
            for idx, uid in enumerate(user_ids):
                setup_session.add(
                    User(
                        id=uid,
                        full_name=f"Concurrent User {idx}",
                        email=f"race-{uid.hex[:8]}@eventra.dev",
                        password_hash=hash_password("RacePass!2026"),
                        role=UserRole.CUSTOMER,
                    )
                )
            setup_session.add(
                Event(
                    id=event_id,
                    event_code=f"RACE-{event_id.hex[:8].upper()}",
                    name="Last Seat Concert",
                    description="Concurrency verification event",
                    venue="Bengaluru",
                    category="Music",
                    start_datetime=now + timedelta(days=5),
                    end_datetime=now + timedelta(days=5, hours=3),
                    ticket_price=Decimal("100.00"),
                    total_seats=5,
                    available_seats=available,
                )
            )

        barrier = Barrier(len(user_ids))

        def attempt_booking(uid: uuid4.__class__) -> str:  # type: ignore[valid-type]
            worker_session = session_factory()
            try:
                service = BookingService(
                    event_repo=SqlAlchemyEventRepository(worker_session),
                    booking_repo=SqlAlchemyBookingRepository(worker_session),
                    audit_repo=SqlAlchemyAuditLogRepository(worker_session),
                    uow_factory=lambda: transaction_scope(worker_session),
                    clock=utc_now,
                )
                actor = worker_session.get(User, uid)
                assert actor is not None
                barrier.wait(timeout=10)
                service.book_event(event_id=event_id, tickets=1, actor=actor, seat_numbers=[5])
                return "SUCCESS"
            except ConflictError as exc:
                return exc.code
            finally:
                worker_session.close()

        with ThreadPoolExecutor(max_workers=len(user_ids)) as pool:
            outcomes = list(pool.map(attempt_booking, user_ids))

        assert outcomes.count("SUCCESS") == 1
        assert (
            outcomes.count("INSUFFICIENT_SEATS" if available == 1 else "SEAT_UNAVAILABLE")
            == len(user_ids) - 1
        )

        verify_session = session_factory()
        try:
            refreshed = verify_session.get(Event, event_id)
            assert refreshed is not None
            assert refreshed.available_seats == available - 1
            confirmed_seats = verify_session.scalar(
                select(func.coalesce(func.sum(Booking.ticket_quantity), 0)).where(
                    Booking.event_id == event_id,
                    Booking.status == BookingStatus.CONFIRMED,
                )
            )
            assert confirmed_seats == 1
        finally:
            verify_session.close()
    finally:
        cleanup_session = session_factory()
        try:
            with transaction_scope(cleanup_session):
                cleanup_session.execute(
                    text("DELETE FROM audit_logs WHERE actor_user_id = ANY(:uids)"),
                    {"uids": user_ids},
                )
                cleanup_session.execute(
                    text("DELETE FROM bookings WHERE event_id = :eid"),
                    {"eid": event_id},
                )
                cleanup_session.execute(
                    text("DELETE FROM events WHERE id = :eid"),
                    {"eid": event_id},
                )
                cleanup_session.execute(
                    text("DELETE FROM users WHERE id = ANY(:uids)"),
                    {"uids": user_ids},
                )
        finally:
            cleanup_session.close()
            engine.dispose()


@pytest.mark.postgres
def test_50_parallel_bookings_for_10_seats_against_postgres() -> None:
    """50 concurrent booking attempts for 10 seats must yield 10 successes and 0 oversells."""
    settings = get_settings()
    engine = create_engine(settings.database_url, pool_size=25, max_overflow=30, pool_pre_ping=True)
    session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    now = utc_now()
    event_id = uuid4()
    user_ids = [uuid4() for _ in range(50)]

    setup_session = session_factory()
    try:
        with transaction_scope(setup_session):
            for idx, uid in enumerate(user_ids):
                setup_session.add(
                    User(
                        id=uid,
                        full_name=f"Scale User {idx}",
                        email=f"scale-{uid.hex[:8]}@eventra.dev",
                        password_hash=hash_password("ScalePass!2026"),
                        role=UserRole.CUSTOMER,
                    )
                )
            setup_session.add(
                Event(
                    id=event_id,
                    event_code=f"SCALE50-{event_id.hex[:8].upper()}",
                    name="50-Way Contention Event",
                    description="High-contention PostgreSQL booking verification",
                    venue="Bengaluru Arena",
                    category="Technology",
                    start_datetime=now + timedelta(days=5),
                    end_datetime=now + timedelta(days=5, hours=3),
                    ticket_price=Decimal("100.00"),
                    total_seats=10,
                    available_seats=10,
                )
            )

        barrier = Barrier(len(user_ids))

        def attempt_booking(uid: uuid4.__class__) -> str:  # type: ignore[valid-type]
            worker_session = session_factory()
            try:
                service = BookingService(
                    event_repo=SqlAlchemyEventRepository(worker_session),
                    booking_repo=SqlAlchemyBookingRepository(worker_session),
                    audit_repo=SqlAlchemyAuditLogRepository(worker_session),
                    uow_factory=lambda: transaction_scope(worker_session),
                    clock=utc_now,
                )
                actor = worker_session.get(User, uid)
                assert actor is not None
                barrier.wait(timeout=20)
                service.book_event(
                    event_id=event_id,
                    tickets=1,
                    actor=actor,
                    seat_numbers=[user_ids.index(uid) % 10 + 1],
                )
                return "SUCCESS"
            except ConflictError as exc:
                return exc.code
            finally:
                worker_session.close()

        with ThreadPoolExecutor(max_workers=len(user_ids)) as pool:
            outcomes = list(pool.map(attempt_booking, user_ids))

        assert outcomes.count("SUCCESS") == 10
        assert outcomes.count("INSUFFICIENT_SEATS") + outcomes.count("SEAT_UNAVAILABLE") == 40

        verify_session = session_factory()
        try:
            refreshed = verify_session.get(Event, event_id)
            assert refreshed is not None
            assert refreshed.available_seats == 0
            confirmed_seats = verify_session.scalar(
                select(func.coalesce(func.sum(Booking.ticket_quantity), 0)).where(
                    Booking.event_id == event_id,
                    Booking.status == BookingStatus.CONFIRMED,
                )
            )
            assert confirmed_seats == 10
        finally:
            verify_session.close()
    finally:
        cleanup_session = session_factory()
        try:
            with transaction_scope(cleanup_session):
                cleanup_session.execute(
                    text("DELETE FROM audit_logs WHERE actor_user_id = ANY(:uids)"),
                    {"uids": user_ids},
                )
                cleanup_session.execute(
                    text("DELETE FROM bookings WHERE event_id = :eid"),
                    {"eid": event_id},
                )
                cleanup_session.execute(
                    text("DELETE FROM events WHERE id = :eid"),
                    {"eid": event_id},
                )
                cleanup_session.execute(
                    text("DELETE FROM users WHERE id = ANY(:uids)"),
                    {"uids": user_ids},
                )
        finally:
            cleanup_session.close()
            engine.dispose()


@pytest.mark.postgres
def test_simultaneous_double_cancel_restores_seats_once_against_postgres() -> None:
    """Two concurrent cancellations of the same booking yield 1 success, 1 conflict."""
    settings = get_settings()
    engine = create_engine(settings.database_url, pool_size=6, max_overflow=2, pool_pre_ping=True)
    session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    now = utc_now()
    user_id = uuid4()
    event_id = uuid4()
    booking_id = uuid4()

    setup_session = session_factory()
    try:
        with transaction_scope(setup_session):
            user = User(
                id=user_id,
                full_name="Cancel Racer",
                email=f"cancel-race-{user_id.hex[:8]}@eventra.dev",
                password_hash=hash_password("CancelPass!2026"),
                role=UserRole.CUSTOMER,
            )
            event = Event(
                id=event_id,
                event_code=f"CRACE-{event_id.hex[:8].upper()}",
                name="Double Cancel Race Event",
                description="Concurrency cancellation verification",
                venue="Pune",
                category="Music",
                start_datetime=now + timedelta(days=5),
                end_datetime=now + timedelta(days=5, hours=3),
                ticket_price=Decimal("75.00"),
                total_seats=10,
                available_seats=10,
            )
            setup_session.add_all([user, event])

        book_session = session_factory()
        try:
            service = BookingService(
                event_repo=SqlAlchemyEventRepository(book_session),
                booking_repo=SqlAlchemyBookingRepository(book_session),
                audit_repo=SqlAlchemyAuditLogRepository(book_session),
                uow_factory=lambda: transaction_scope(book_session),
                clock=utc_now,
            )
            actor = book_session.get(User, user_id)
            assert actor is not None
            booking, _ = service.book_event(
                event_id=event_id, tickets=3, actor=actor, seat_numbers=[2, 3, 4]
            )
            booking_id = booking.id
        finally:
            book_session.close()

        barrier = Barrier(2)

        def attempt_cancel(_idx: int) -> str:
            worker_session = session_factory()
            try:
                service = BookingService(
                    event_repo=SqlAlchemyEventRepository(worker_session),
                    booking_repo=SqlAlchemyBookingRepository(worker_session),
                    audit_repo=SqlAlchemyAuditLogRepository(worker_session),
                    uow_factory=lambda: transaction_scope(worker_session),
                    clock=utc_now,
                )
                actor = worker_session.get(User, user_id)
                assert actor is not None
                barrier.wait(timeout=10)
                service.cancel_booking(booking_id=booking_id, actor=actor)
                return "SUCCESS"
            except ConflictError as exc:
                return exc.code
            finally:
                worker_session.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(attempt_cancel, [0, 1]))

        assert outcomes.count("SUCCESS") == 1
        assert outcomes.count("BOOKING_ALREADY_CANCELLED") == 1

        verify_session = session_factory()
        try:
            refreshed = verify_session.get(Event, event_id)
            assert refreshed is not None
            assert refreshed.available_seats == 10
        finally:
            verify_session.close()
    finally:
        cleanup_session = session_factory()
        try:
            with transaction_scope(cleanup_session):
                cleanup_session.execute(
                    text("DELETE FROM audit_logs WHERE actor_user_id = :uid"),
                    {"uid": user_id},
                )
                cleanup_session.execute(
                    text("DELETE FROM bookings WHERE event_id = :eid"),
                    {"eid": event_id},
                )
                cleanup_session.execute(
                    text("DELETE FROM events WHERE id = :eid"),
                    {"eid": event_id},
                )
                cleanup_session.execute(
                    text("DELETE FROM users WHERE id = :uid"),
                    {"uid": user_id},
                )
        finally:
            cleanup_session.close()
            engine.dispose()
