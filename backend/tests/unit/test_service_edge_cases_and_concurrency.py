from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta
from decimal import Decimal
from threading import Barrier, Lock
from uuid import UUID, uuid4

import pytest
from app.core.config import Settings
from app.core.security import hash_password
from app.exceptions.domain import (
    BadRequestError,
    ConflictError,
    NotFoundError,
    UnauthorizedError,
)
from app.models import AuditLog, Booking, Event, RefreshTokenSession, User
from app.models.enums import BookingStatus, UserRole
from app.schemas.auth import RegisterRequest
from app.schemas.event import EventCreateRequest, EventSearchParams, EventUpdateRequest
from app.services.auth_service import AuthService
from app.services.booking_service import BookingService
from app.services.event_service import EventService
from app.utils.clock import utc_now
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError


class _StubAuditRepo:
    def __init__(self) -> None:
        self.entries: list[AuditLog] = []

    def add(self, entry: AuditLog) -> None:
        self.entries.append(entry)


class _StubUserRepo:
    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}

    def get_by_id(self, user_id: UUID) -> User | None:
        return self.users.get(user_id)

    def get_by_email(self, email: str) -> User | None:
        norm = email.strip().lower()
        return next((u for u in self.users.values() if u.email == norm), None)

    def add(self, user: User) -> None:
        self.users[user.id] = user


class _StubRefreshRepo:
    def __init__(self) -> None:
        self.sessions: dict[str, RefreshTokenSession] = {}

    def add(self, session_record: RefreshTokenSession) -> None:
        self.sessions[session_record.token_hash] = session_record

    def get_by_token_hash(self, token_hash: str) -> RefreshTokenSession | None:
        return self.sessions.get(token_hash)

    def revoke(self, session_record: RefreshTokenSession, revoked_at: datetime) -> None:
        session_record.revoked_at = revoked_at

    def revoke_all_for_user(self, user_id: UUID, revoked_at: datetime) -> None:
        for item in self.sessions.values():
            if item.user_id == user_id and item.revoked_at is None:
                item.revoked_at = revoked_at


class _ThreadSafeEventRepo:
    def __init__(self) -> None:
        self.events: dict[UUID, Event] = {}
        self.raise_on_add: Exception | None = None

    def get_by_id(self, event_id: UUID) -> Event | None:
        return self.events.get(event_id)

    def get_by_id_for_update(self, event_id: UUID) -> Event | None:
        return self.events.get(event_id)

    def get_by_code(self, event_code: str) -> Event | None:
        norm = event_code.strip().upper()
        return next((ev for ev in self.events.values() if ev.event_code == norm), None)

    def add(self, event: Event) -> None:
        if self.raise_on_add is not None:
            raise self.raise_on_add
        self.events[event.id] = event

    def delete(self, event: Event) -> None:
        self.events.pop(event.id, None)

    def search(self, params: EventSearchParams, now: datetime) -> tuple[list[Event], int]:
        return list(self.events.values()), len(self.events)


class _ThreadSafeBookingRepo:
    def __init__(self) -> None:
        self.bookings: dict[UUID, Booking] = {}
        self.raise_on_add: Exception | None = None

    def assigned_numbers(self, event_id: UUID) -> set[int]:
        return {
            n
            for b in self.bookings.values()
            if b.event_id == event_id and b.status.value == "CONFIRMED"
            for n in (b.seat_numbers or [])
        }

    def exists_for_event(self, event_id: UUID) -> bool:
        return any(b.event_id == event_id for b in self.bookings.values())

    def get_by_id(self, booking_id: UUID) -> Booking | None:
        return self.bookings.get(booking_id)

    def get_by_id_for_update(self, booking_id: UUID) -> Booking | None:
        return self.bookings.get(booking_id)

    def get_by_idempotency_key(
        self,
        user_id: UUID,
        event_id: UUID,
        idempotency_key: str,
    ) -> Booking | None:
        return next(
            (
                b
                for b in self.bookings.values()
                if b.user_id == user_id
                and b.event_id == event_id
                and b.idempotency_key == idempotency_key
            ),
            None,
        )

    def add(self, booking: Booking) -> None:
        if self.raise_on_add is not None:
            raise self.raise_on_add
        self.bookings[booking.id] = booking

    def list_by_user(
        self,
        user_id: UUID,
        status: BookingStatus | None,
        page: int,
        page_size: int,
        event_starts_after: datetime | None = None,
        event_starts_before: datetime | None = None,
    ) -> tuple[list[Booking], int]:
        items = [b for b in self.bookings.values() if b.user_id == user_id]
        if status is not None:
            items = [b for b in items if b.status == status]
        return items, len(items)


def _noop_uow() -> Iterator[None]:
    @contextmanager
    def _cm() -> Iterator[None]:
        yield

    return _cm()


def _make_user(role: UserRole = UserRole.CUSTOMER) -> User:
    uid = uuid4()
    return User(
        id=uid,
        full_name="Test Actor",
        email=f"user-{uid.hex[:8]}@eventra.dev",
        password_hash=hash_password("ValidPass!2026"),
        role=role,
    )


def _make_event(
    *,
    total_seats: int = 10,
    available_seats: int = 10,
    offset_days: int = 5,
) -> Event:
    now = utc_now()
    return Event(
        id=uuid4(),
        event_code=f"EVT-{uuid4().hex[:6].upper()}",
        name="Craft Engineering Forum",
        description="Deep architectural workshop.",
        venue="Bengaluru",
        category="Technology",
        start_datetime=now + timedelta(days=offset_days),
        end_datetime=now + timedelta(days=offset_days, hours=4),
        ticket_price=Decimal("45.00"),
        total_seats=total_seats,
        available_seats=available_seats,
    )


def test_booking_service_handles_integrity_race_idempotency_and_missing_records() -> None:
    actor = _make_user()
    event = _make_event(total_seats=10, available_seats=10)
    event_repo = _ThreadSafeEventRepo()
    event_repo.add(event)
    booking_repo = _ThreadSafeBookingRepo()
    audit_repo = _StubAuditRepo()
    service = BookingService(
        event_repo=event_repo,
        booking_repo=booking_repo,
        audit_repo=audit_repo,
        uow_factory=_noop_uow,
        clock=utc_now,
    )

    winning = Booking(
        id=uuid4(),
        booking_reference="EVT-WINNER01",
        user_id=actor.id,
        event_id=event.id,
        ticket_quantity=2,
        seat_numbers=[1, 2],
        unit_price=Decimal("45.00"),
        total_price=Decimal("90.00"),
        status=BookingStatus.CONFIRMED,
        booked_at=utc_now(),
        idempotency_key="retry-key-1",
    )
    winning.event = event

    # Simulate IntegrityError due to concurrent idempotent insert with matching ticket count
    class _RaceBookingRepo(_ThreadSafeBookingRepo):
        def get_by_idempotency_key(
            self,
            user_id: UUID,
            event_id: UUID,
            idempotency_key: str,
        ) -> Booking | None:
            # First pre-check returns None; post-IntegrityError returns committed row
            if self._calls == 0:
                self._calls += 1
                return None
            return winning

        def __init__(self) -> None:
            super().__init__()
            self._calls = 0

        def add(self, booking: Booking) -> None:
            raise IntegrityError("INSERT", {}, Exception("duplicate key"))

    race_repo = _RaceBookingRepo()
    race_service = BookingService(
        event_repo=event_repo,
        booking_repo=race_repo,
        audit_repo=audit_repo,
        uow_factory=_noop_uow,
        clock=utc_now,
    )
    returned, replayed = race_service.book_event(
        event_id=event.id,
        tickets=2,
        seat_numbers=[1, 2],
        actor=actor,
        idempotency_key="retry-key-1",
    )
    assert replayed is True
    assert returned.booking_reference == "EVT-WINNER01"

    # Simulate IntegrityError with mismatched ticket quantity -> IDEMPOTENCY_KEY_CONFLICT
    race_repo._calls = 0
    with pytest.raises(ConflictError) as conflict_exc:
        race_service.book_event(
            event_id=event.id,
            tickets=3,
            seat_numbers=[3, 4, 5],
            actor=actor,
            idempotency_key="retry-key-1",
        )
    assert conflict_exc.value.code == "IDEMPOTENCY_KEY_CONFLICT"

    # Simulate IntegrityError without idempotency key -> BOOKING_CONFLICT
    booking_repo.raise_on_add = IntegrityError("INSERT", {}, Exception("conflict"))
    with pytest.raises(ConflictError) as generic_exc:
        service.book_event(event_id=event.id, tickets=1, actor=actor, seat_numbers=[10])
    assert generic_exc.value.code == "BOOKING_CONFLICT"
    booking_repo.raise_on_add = None

    # Cancellation edge cases: nonexistent booking, missing parent event, disappeared lock row
    with pytest.raises(NotFoundError) as missing_bk:
        service.cancel_booking(booking_id=uuid4(), actor=actor)
    assert missing_bk.value.code == "BOOKING_NOT_FOUND"

    orphan_booking = Booking(
        id=uuid4(),
        booking_reference="EVT-ORPHAN",
        user_id=actor.id,
        event_id=uuid4(),
        ticket_quantity=1,
        unit_price=Decimal("10.00"),
        total_price=Decimal("10.00"),
        status=BookingStatus.CONFIRMED,
        booked_at=utc_now(),
    )
    booking_repo.bookings[orphan_booking.id] = orphan_booking
    with pytest.raises(NotFoundError) as missing_ev:
        service.cancel_booking(booking_id=orphan_booking.id, actor=actor)
    assert missing_ev.value.code == "EVENT_NOT_FOUND"

    class _DisappearingBookingRepo(_ThreadSafeBookingRepo):
        def get_by_id_for_update(self, booking_id: UUID) -> Booking | None:
            return None

    disappear_repo = _DisappearingBookingRepo()
    disappear_repo.bookings[winning.id] = winning
    disappear_service = BookingService(
        event_repo=event_repo,
        booking_repo=disappear_repo,
        audit_repo=audit_repo,
        uow_factory=_noop_uow,
        clock=utc_now,
    )
    with pytest.raises(NotFoundError) as vanished_bk:
        disappear_service.cancel_booking(booking_id=winning.id, actor=actor)
    assert vanished_bk.value.code == "BOOKING_NOT_FOUND"


def test_booking_service_concurrent_threads_and_rollback_preserve_inventory() -> None:
    """Verify mutual-exclusion UoW concurrency prevents overselling the final seat."""
    event = _make_event(total_seats=10, available_seats=1)
    event_repo = _ThreadSafeEventRepo()
    event_repo.add(event)
    booking_repo = _ThreadSafeBookingRepo()
    audit_repo = _StubAuditRepo()
    tx_lock = Lock()

    @contextmanager
    def _locked_uow() -> Iterator[None]:
        with tx_lock:
            snapshot_seats = event.available_seats
            snapshot_bookings = dict(booking_repo.bookings)
            try:
                yield
            except Exception:
                event.available_seats = snapshot_seats
                booking_repo.bookings = snapshot_bookings
                raise

    service = BookingService(
        event_repo=event_repo,
        booking_repo=booking_repo,
        audit_repo=audit_repo,
        uow_factory=_locked_uow,
        clock=utc_now,
    )
    actors = [_make_user() for _ in range(10)]
    barrier = Barrier(len(actors))

    def _worker(actor: User) -> str:
        barrier.wait(timeout=5)
        try:
            service.book_event(event_id=event.id, tickets=1, actor=actor, seat_numbers=[10])
            return "CONFIRMED"
        except ConflictError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=len(actors)) as pool:
        results = list(pool.map(_worker, actors))

    assert results.count("CONFIRMED") == 1
    assert results.count("INSUFFICIENT_SEATS") == len(actors) - 1
    assert event.available_seats == 0
    assert len(booking_repo.bookings) == 1


def test_event_service_and_schema_edge_cases() -> None:
    admin = _make_user(role=UserRole.ADMIN)
    event_repo = _ThreadSafeEventRepo()
    booking_repo = _ThreadSafeBookingRepo()
    audit_repo = _StubAuditRepo()
    service = EventService(
        event_repo=event_repo,
        booking_repo=booking_repo,
        audit_repo=audit_repo,
        uow_factory=_noop_uow,
        clock=utc_now,
    )

    ev1 = _make_event(total_seats=50, available_seats=50)
    ev2 = _make_event(total_seats=50, available_seats=50)
    event_repo.add(ev1)
    event_repo.add(ev2)

    # Duplicate code conflict on update
    with pytest.raises(ConflictError) as dup_code:
        service.update_event(ev1.id, EventUpdateRequest(event_code=ev2.event_code), admin)
    assert dup_code.value.code == "EVENT_CODE_ALREADY_EXISTS"

    # End <= start rejected on update
    with pytest.raises(BadRequestError) as bad_dates:
        service.update_event(
            ev1.id,
            EventUpdateRequest(end_datetime=ev1.start_datetime - timedelta(minutes=1)),
            admin,
        )
    assert bad_dates.value.code == "INVALID_EVENT_DATES"

    # Start in the past rejected on update
    with pytest.raises(BadRequestError) as past_start:
        service.update_event(
            ev1.id,
            EventUpdateRequest(start_datetime=utc_now() - timedelta(hours=2)),
            admin,
        )
    assert past_start.value.code == "INVALID_EVENT_DATES"

    # Missing event on update, add_seats, delete
    for fn in (
        lambda: service.update_event(uuid4(), EventUpdateRequest(name="Missing"), admin),
        lambda: service.add_seats(uuid4(), 5, admin),
        lambda: service.delete_event(uuid4(), admin),
    ):
        with pytest.raises(NotFoundError):
            fn()

    # Create/Update IntegrityError translated to EVENT_CODE_ALREADY_EXISTS
    now = utc_now()
    event_repo.raise_on_add = IntegrityError("INSERT", {}, Exception("dup"))
    with pytest.raises(ConflictError) as create_conflict:
        service.create_event(
            EventCreateRequest(
                event_code="RACE-CODE",
                name="Race Code Event",
                description="desc",
                venue="Venue",
                category="Tech",
                start_datetime=now + timedelta(days=3),
                end_datetime=now + timedelta(days=3, hours=2),
                ticket_price=Decimal("10.00"),
                total_seats=20,
            ),
            admin,
        )
    assert create_conflict.value.code == "EVENT_CODE_ALREADY_EXISTS"
    event_repo.raise_on_add = None

    # Schema validation edges: whitespace-only full name and invalid update fields
    with pytest.raises(ValidationError):
        RegisterRequest(full_name="   ", email="a@b.com", password="ValidPassword!2026")
    with pytest.raises(ValidationError):
        EventUpdateRequest(event_code="a", name="  ", ticket_price=Decimal("10.00"))
    req = EventUpdateRequest(description="  trimmed  ", image_url="   ")
    assert req.description == "trimmed"
    assert req.image_url is None


def test_auth_service_edge_cases_missing_revoked_and_expired_sessions() -> None:
    user_repo = _StubUserRepo()
    refresh_repo = _StubRefreshRepo()
    audit_repo = _StubAuditRepo()
    settings = Settings(jwt_secret_key="test-secret-key-with-at-least-32-chars")
    service = AuthService(
        user_repo=user_repo,
        refresh_token_repo=refresh_repo,
        audit_repo=audit_repo,
        settings=settings,
        uow_factory=_noop_uow,
        clock=utc_now,
    )

    with pytest.raises(UnauthorizedError):
        service.refresh("nonexistent-refresh-token")

    # Logout with unknown token should exit cleanly without audit log
    service.logout("unknown-token")
    assert len(audit_repo.entries) == 0

    # Expired token & missing owning user
    from app.core.security import hash_refresh_token

    expired_raw = "expired-raw-token"
    refresh_repo.add(
        RefreshTokenSession(
            id=uuid4(),
            user_id=uuid4(),
            token_hash=hash_refresh_token(expired_raw),
            expires_at=utc_now() - timedelta(minutes=5),
            revoked_at=None,
            created_at=utc_now() - timedelta(days=1),
        )
    )
    with pytest.raises(UnauthorizedError):
        service.refresh(expired_raw)

    orphan_raw = "orphan-raw-token"
    refresh_repo.add(
        RefreshTokenSession(
            id=uuid4(),
            user_id=uuid4(),
            token_hash=hash_refresh_token(orphan_raw),
            expires_at=utc_now() + timedelta(days=1),
            revoked_at=None,
            created_at=utc_now(),
        )
    )
    with pytest.raises(UnauthorizedError):
        service.refresh(orphan_raw)
