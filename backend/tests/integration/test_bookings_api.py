from collections.abc import Generator
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest
from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_password
from app.dependencies.services import get_auth_service, get_booking_service, get_event_service
from app.main import create_app
from app.models import AuditLog, Booking, Event, RefreshTokenSession, User
from app.models.enums import BookingStatus, UserRole
from app.schemas.event import EventSearchParams
from app.services.auth_service import AuthService
from app.services.booking_service import BookingService
from app.services.event_service import EventService
from app.utils.clock import utc_now
from fastapi.testclient import TestClient


class TransactionalInMemoryStore:
    """In-memory store supporting atomic commit/rollback snapshots for testing rollbacks."""

    def __init__(self) -> None:
        self.events: dict[UUID, Event] = {}
        self.bookings: dict[UUID, Booking] = {}
        self.audits: list[AuditLog] = []
        self.fail_on_next_audit: bool = False


def _clone_event(ev: Event) -> Event:
    return Event(
        id=ev.id,
        event_code=ev.event_code,
        name=ev.name,
        description=ev.description,
        venue=ev.venue,
        category=ev.category,
        start_datetime=ev.start_datetime,
        end_datetime=ev.end_datetime,
        ticket_price=ev.ticket_price,
        total_seats=ev.total_seats,
        available_seats=ev.available_seats,
        image_url=ev.image_url,
        created_at=ev.created_at,
        updated_at=ev.updated_at,
    )


def _clone_booking(bk: Booking) -> Booking:
    return Booking(
        id=bk.id,
        booking_reference=bk.booking_reference,
        user_id=bk.user_id,
        event_id=bk.event_id,
        ticket_quantity=bk.ticket_quantity,
        seat_numbers=bk.seat_numbers,
        unit_price=bk.unit_price,
        total_price=bk.total_price,
        status=bk.status,
        booked_at=bk.booked_at,
        cancelled_at=bk.cancelled_at,
        idempotency_key=bk.idempotency_key,
    )


class SnapshotInMemoryUoW:
    def __init__(self, store: TransactionalInMemoryStore) -> None:
        self._store = store
        self._events_snap: dict[UUID, Event] = {}
        self._bookings_snap: dict[UUID, Booking] = {}
        self._audits_snap: list[AuditLog] = []

    def __enter__(self) -> "SnapshotInMemoryUoW":
        self._events_snap = {k: _clone_event(v) for k, v in self._store.events.items()}
        self._bookings_snap = {k: _clone_booking(v) for k, v in self._store.bookings.items()}
        self._audits_snap = list(self._store.audits)
        return self

    def __exit__(self, exc_type: Any, _exc: Any, _tb: Any) -> None:
        if exc_type is not None:
            self._store.events = self._events_snap
            self._store.bookings = self._bookings_snap
            self._store.audits = self._audits_snap
            for bk in self._store.bookings.values():
                if bk.event_id in self._store.events:
                    bk.event = self._store.events[bk.event_id]


class InMemoryUserRepo:
    def __init__(self) -> None:
        self.by_id: dict[UUID, User] = {}
        self.by_email: dict[str, User] = {}

    def get_by_id(self, user_id: UUID) -> User | None:
        return self.by_id.get(user_id)

    def get_by_email(self, email: str) -> User | None:
        return self.by_email.get(email.strip().lower())

    def add(self, user: User) -> None:
        self.by_id[user.id] = user
        self.by_email[user.email] = user


class InMemoryRefreshRepo:
    def add(self, session_record: RefreshTokenSession) -> None:
        pass

    def get_by_token_hash(self, token_hash: str) -> RefreshTokenSession | None:
        return None

    def revoke(self, session_record: RefreshTokenSession, revoked_at: datetime) -> None:
        pass

    def revoke_all_for_user(self, user_id: UUID, revoked_at: datetime) -> None:
        pass


class StoreAuditRepo:
    def __init__(self, store: TransactionalInMemoryStore) -> None:
        self._store = store

    def add(self, entry: AuditLog) -> None:
        if self._store.fail_on_next_audit:
            self._store.fail_on_next_audit = False
            raise RuntimeError("Simulated database failure during commit")
        self._store.audits.append(entry)


class StoreEventRepo:
    def __init__(self, store: TransactionalInMemoryStore) -> None:
        self._store = store

    def get_by_id(self, event_id: UUID) -> Event | None:
        return self._store.events.get(event_id)

    def get_by_id_for_update(self, event_id: UUID) -> Event | None:
        return self._store.events.get(event_id)

    def get_by_code(self, event_code: str) -> Event | None:
        norm = event_code.strip().upper()
        return next((e for e in self._store.events.values() if e.event_code == norm), None)

    def add(self, event: Event) -> None:
        self._store.events[event.id] = event

    def delete(self, event: Event) -> None:
        self._store.events.pop(event.id, None)

    def search(self, params: EventSearchParams, now: datetime) -> tuple[list[Event], int]:
        items = list(self._store.events.values())
        return items, len(items)


class StoreBookingRepo:
    def __init__(self, store: TransactionalInMemoryStore) -> None:
        self._store = store

    def assigned_numbers(self, event_id: UUID) -> set[int]:
        return {
            n
            for b in self._store.bookings.values()
            if b.event_id == event_id and b.status.value == "CONFIRMED"
            for n in (b.seat_numbers or [])
        }

    def exists_for_event(self, event_id: UUID) -> bool:
        return any(b.event_id == event_id for b in self._store.bookings.values())

    def get_by_id(self, booking_id: UUID) -> Booking | None:
        return self._store.bookings.get(booking_id)

    def get_by_id_for_update(self, booking_id: UUID) -> Booking | None:
        return self._store.bookings.get(booking_id)

    def get_by_idempotency_key(
        self,
        user_id: UUID,
        event_id: UUID,
        idempotency_key: str,
    ) -> Booking | None:
        return next(
            (
                b
                for b in self._store.bookings.values()
                if b.user_id == user_id
                and b.event_id == event_id
                and b.idempotency_key == idempotency_key
            ),
            None,
        )

    def add(self, booking: Booking) -> None:
        if booking.event_id in self._store.events:
            booking.event = self._store.events[booking.event_id]
        self._store.bookings[booking.id] = booking

    def list_by_user(
        self,
        user_id: UUID,
        status: BookingStatus | None,
        page: int,
        page_size: int,
        event_starts_after: datetime | None = None,
        event_starts_before: datetime | None = None,
    ) -> tuple[list[Booking], int]:
        filtered = [b for b in self._store.bookings.values() if b.user_id == user_id]
        if status is not None:
            filtered = [b for b in filtered if b.status == status]
        if event_starts_after is not None:
            filtered = [b for b in filtered if b.event.start_datetime > event_starts_after]
        if event_starts_before is not None:
            filtered = [b for b in filtered if b.event.start_datetime <= event_starts_before]
        for b in filtered:
            if b.event_id in self._store.events:
                b.event = self._store.events[b.event_id]
        filtered.sort(key=lambda b: (b.booked_at, b.id), reverse=True)
        total = len(filtered)
        offset = (page - 1) * page_size
        return filtered[offset : offset + page_size], total


@pytest.fixture()
def bookings_ctx() -> Generator[dict[str, Any], None, None]:
    settings = Settings(
        app_env="test",
        jwt_secret_key="bookings-test-jwt-secret-at-least-32-bytes!",
    )
    now_ref = [utc_now()]
    store = TransactionalInMemoryStore()
    user_repo = InMemoryUserRepo()

    admin = User(
        id=uuid4(),
        full_name="Admin",
        email="admin@eventra.dev",
        password_hash=hash_password("AdminPass!2026"),
        role=UserRole.ADMIN,
        created_at=now_ref[0],
        updated_at=now_ref[0],
    )
    user_a = User(
        id=uuid4(),
        full_name="Alice Customer",
        email="alice@eventra.dev",
        password_hash=hash_password("AlicePass!2026"),
        role=UserRole.CUSTOMER,
        created_at=now_ref[0],
        updated_at=now_ref[0],
    )
    user_b = User(
        id=uuid4(),
        full_name="Bob Customer",
        email="bob@eventra.dev",
        password_hash=hash_password("BobPass!2026"),
        role=UserRole.CUSTOMER,
        created_at=now_ref[0],
        updated_at=now_ref[0],
    )
    for u in (admin, user_a, user_b):
        user_repo.add(u)

    future_event = Event(
        id=uuid4(),
        event_code="CRAFT-2026",
        name="Craftsmanship Conf",
        description="TDD and architecture",
        venue="Bengaluru",
        category="Technology",
        start_datetime=now_ref[0] + timedelta(days=5),
        end_datetime=now_ref[0] + timedelta(days=5, hours=6),
        ticket_price=Decimal("49.99"),
        total_seats=10,
        available_seats=10,
        created_at=now_ref[0],
        updated_at=now_ref[0],
    )
    past_event = Event(
        id=uuid4(),
        event_code="PAST-2025",
        name="Old Conf",
        description="Already passed",
        venue="Pune",
        category="Technology",
        start_datetime=now_ref[0] - timedelta(hours=2),
        end_datetime=now_ref[0] + timedelta(hours=2),
        ticket_price=Decimal("25.00"),
        total_seats=50,
        available_seats=50,
        created_at=now_ref[0],
        updated_at=now_ref[0],
    )
    sold_out_event = Event(
        id=uuid4(),
        event_code="SOLDOUT-2026",
        name="Sold Out Show",
        description="Zero seats left",
        venue="Mumbai",
        category="Music",
        start_datetime=now_ref[0] + timedelta(days=3),
        end_datetime=now_ref[0] + timedelta(days=3, hours=3),
        ticket_price=Decimal("75.00"),
        total_seats=5,
        available_seats=0,
        created_at=now_ref[0],
        updated_at=now_ref[0],
    )
    for ev in (future_event, past_event, sold_out_event):
        store.events[ev.id] = ev

    admin_token = create_access_token(admin.id, admin.role, settings)
    alice_token = create_access_token(user_a.id, user_a.role, settings)
    bob_token = create_access_token(user_b.id, user_b.role, settings)

    app = create_app(settings_override=settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_auth_service] = lambda: AuthService(
        user_repo=user_repo,
        refresh_token_repo=InMemoryRefreshRepo(),
        audit_repo=StoreAuditRepo(store),
        uow_factory=lambda: SnapshotInMemoryUoW(store),
        settings=settings,
        clock=lambda: now_ref[0],
    )
    app.dependency_overrides[get_event_service] = lambda: EventService(
        event_repo=StoreEventRepo(store),
        booking_repo=StoreBookingRepo(store),
        audit_repo=StoreAuditRepo(store),
        uow_factory=lambda: SnapshotInMemoryUoW(store),
        clock=lambda: now_ref[0],
    )
    app.dependency_overrides[get_booking_service] = lambda: BookingService(
        event_repo=StoreEventRepo(store),
        booking_repo=StoreBookingRepo(store),
        audit_repo=StoreAuditRepo(store),
        uow_factory=lambda: SnapshotInMemoryUoW(store),
        clock=lambda: now_ref[0],
    )

    with TestClient(app) as client:
        yield {
            "client": client,
            "store": store,
            "now_ref": now_ref,
            "admin_headers": {"Authorization": f"Bearer {admin_token}"},
            "alice_headers": {"Authorization": f"Bearer {alice_token}"},
            "alice_id": user_a.id,
            "bob_headers": {"Authorization": f"Bearer {bob_token}"},
            "future_event": future_event,
            "past_event": past_event,
            "sold_out_event": sold_out_event,
        }


@pytest.mark.integration
def test_unauthenticated_booking_and_history_rejected(bookings_ctx: dict[str, Any]) -> None:
    client: TestClient = bookings_ctx["client"]
    ev_id = bookings_ctx["future_event"].id

    assert (
        client.post(
            f"/api/events/{ev_id}/book", json={"tickets": 1, "seat_numbers": [1]}
        ).status_code
        == 401
    )
    assert client.post(f"/api/bookings/{uuid4()}/cancel").status_code == 401
    assert client.get("/api/bookings/me").status_code == 401


@pytest.mark.integration
def test_single_and_multi_ticket_booking_deducts_seats_and_snapshots_price(
    bookings_ctx: dict[str, Any],
) -> None:
    client: TestClient = bookings_ctx["client"]
    alice_h = bookings_ctx["alice_headers"]
    admin_h = bookings_ctx["admin_headers"]
    ev: Event = bookings_ctx["future_event"]

    single = client.post(
        f"/api/events/{ev.id}/book", json={"tickets": 1, "seat_numbers": [1]}, headers=alice_h
    )
    assert single.status_code == 201
    s_body = single.json()
    assert s_body["ticket_quantity"] == 1
    assert s_body["unit_price_snapshot"] == "49.99"
    assert s_body["total_price"] == "49.99"
    assert s_body["status"] == "CONFIRMED"
    assert s_body["booking_reference"].startswith("EVT-")
    assert bookings_ctx["store"].events[ev.id].available_seats == 9

    multi = client.post(
        f"/api/events/{ev.id}/book", json={"tickets": 3, "seat_numbers": [2, 3, 4]}, headers=alice_h
    )
    assert multi.status_code == 201
    m_body = multi.json()
    assert m_body["ticket_quantity"] == 3
    assert m_body["unit_price_snapshot"] == "49.99"
    assert m_body["total_price"] == "149.97"
    assert bookings_ctx["store"].events[ev.id].available_seats == 6

    # Update event price after booking -> historical booking prices must NOT change
    upd = client.put(
        f"/api/events/{ev.id}",
        json={"ticket_price": "99.00"},
        headers=admin_h,
    )
    assert upd.status_code == 200

    history = client.get("/api/bookings/me", headers=alice_h)
    assert history.status_code == 200
    assert history.json()["total"] == 2
    for item in history.json()["items"]:
        assert item["unit_price_snapshot"] == "49.99"
        assert item["event"]["event_code"] == "CRAFT-2026"


@pytest.mark.integration
def test_booking_period_filter_is_applied_before_pagination(
    bookings_ctx: dict[str, Any],
) -> None:
    client: TestClient = bookings_ctx["client"]
    actor_id = bookings_ctx["alice_id"]
    store: TransactionalInMemoryStore = bookings_ctx["store"]
    now = bookings_ctx["now_ref"][0]
    future = bookings_ctx["future_event"]
    past = bookings_ctx["past_event"]
    for event, reference in ((future, "EVT-FUTURE-PERIOD"), (past, "EVT-PAST-PERIOD")):
        booking = Booking(
            id=uuid4(),
            booking_reference=reference,
            user_id=actor_id,
            event_id=event.id,
            ticket_quantity=1,
            unit_price=event.ticket_price,
            total_price=event.ticket_price,
            status=BookingStatus.CONFIRMED,
            booked_at=now,
            cancelled_at=None,
            idempotency_key=None,
        )
        booking.event = event
        store.bookings[booking.id] = booking

    upcoming = client.get(
        "/api/bookings/me",
        params={"period": "upcoming", "page_size": 1},
        headers=bookings_ctx["alice_headers"],
    )
    past_result = client.get(
        "/api/bookings/me",
        params={"period": "past", "page_size": 1},
        headers=bookings_ctx["alice_headers"],
    )

    assert upcoming.status_code == 200
    assert upcoming.json()["total"] == 1
    assert upcoming.json()["items"][0]["booking_reference"] == "EVT-FUTURE-PERIOD"
    assert past_result.status_code == 200
    assert past_result.json()["total"] == 1
    assert past_result.json()["items"][0]["booking_reference"] == "EVT-PAST-PERIOD"


@pytest.mark.integration
@pytest.mark.parametrize("raw_tickets", [0, -2, 1.5, 2.0, True, False])
def test_invalid_ticket_quantities_rejected_with_422(
    bookings_ctx: dict[str, Any],
    raw_tickets: Any,
) -> None:
    client: TestClient = bookings_ctx["client"]
    ev_id = bookings_ctx["future_event"].id
    resp = client.post(
        f"/api/events/{ev_id}/book",
        json={"tickets": raw_tickets},
        headers=bookings_ctx["alice_headers"],
    )
    assert resp.status_code == 422


@pytest.mark.integration
def test_insufficient_seats_sold_out_past_and_nonexistent_event(
    bookings_ctx: dict[str, Any],
) -> None:
    client: TestClient = bookings_ctx["client"]
    alice_h = bookings_ctx["alice_headers"]

    # More than available (10 seats)
    too_many = client.post(
        f"/api/events/{bookings_ctx['future_event'].id}/book",
        json={"tickets": 11, "seat_numbers": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]},
        headers=alice_h,
    )
    assert too_many.status_code == 409
    assert too_many.json()["error"]["code"] == "INSUFFICIENT_SEATS"

    # Sold out event
    sold_out = client.post(
        f"/api/events/{bookings_ctx['sold_out_event'].id}/book",
        json={"tickets": 1, "seat_numbers": [1]},
        headers=alice_h,
    )
    assert sold_out.status_code == 409
    assert sold_out.json()["error"]["code"] == "INSUFFICIENT_SEATS"

    # Past event
    past = client.post(
        f"/api/events/{bookings_ctx['past_event'].id}/book",
        json={"tickets": 1, "seat_numbers": [1]},
        headers=alice_h,
    )
    assert past.status_code == 409
    assert past.json()["error"]["code"] == "CANNOT_BOOK_PAST_EVENT"

    # Nonexistent event
    missing = client.post(
        f"/api/events/{uuid4()}/book",
        json={"tickets": 1, "seat_numbers": [1]},
        headers=alice_h,
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "EVENT_NOT_FOUND"


@pytest.mark.integration
def test_booking_rollback_after_simulated_database_error(bookings_ctx: dict[str, Any]) -> None:
    client: TestClient = bookings_ctx["client"]
    store: TransactionalInMemoryStore = bookings_ctx["store"]
    ev_id = bookings_ctx["future_event"].id

    store.fail_on_next_audit = True
    with pytest.raises(RuntimeError, match="Simulated database failure"):
        client.post(
            f"/api/events/{ev_id}/book",
            json={"tickets": 4, "seat_numbers": [1, 2, 3, 4]},
            headers=bookings_ctx["alice_headers"],
        )

    assert store.events[ev_id].available_seats == 10
    assert len(store.bookings) == 0


@pytest.mark.integration
def test_idempotency_key_prevents_duplicate_booking_and_checks_payload(
    bookings_ctx: dict[str, Any],
) -> None:
    client: TestClient = bookings_ctx["client"]
    alice_h = {**bookings_ctx["alice_headers"], "Idempotency-Key": "idem-key-123456"}
    ev_id = bookings_ctx["future_event"].id

    first = client.post(
        f"/api/events/{ev_id}/book", json={"tickets": 2, "seat_numbers": [1, 2]}, headers=alice_h
    )
    assert first.status_code == 201
    assert bookings_ctx["store"].events[ev_id].available_seats == 8

    replay = client.post(
        f"/api/events/{ev_id}/book", json={"tickets": 2, "seat_numbers": [1, 2]}, headers=alice_h
    )
    assert replay.status_code == 200
    assert replay.headers.get("X-Idempotent-Replay") == "true"
    assert replay.json()["id"] == first.json()["id"]
    assert replay.json()["booking_reference"] == first.json()["booking_reference"]
    assert bookings_ctx["store"].events[ev_id].available_seats == 8

    conflict = client.post(
        f"/api/events/{ev_id}/book", json={"tickets": 3, "seat_numbers": [2, 3, 4]}, headers=alice_h
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_KEY_CONFLICT"


@pytest.mark.integration
def test_cancellation_lifecycle_ownership_timing_double_cancel_and_rollback(
    bookings_ctx: dict[str, Any],
) -> None:
    client: TestClient = bookings_ctx["client"]
    store: TransactionalInMemoryStore = bookings_ctx["store"]
    alice_h = bookings_ctx["alice_headers"]
    bob_h = bookings_ctx["bob_headers"]
    ev_id = bookings_ctx["future_event"].id

    booked = client.post(
        f"/api/events/{ev_id}/book",
        json={"tickets": 4, "seat_numbers": [1, 2, 3, 4]},
        headers=alice_h,
    ).json()
    booking_id = booked["id"]
    assert store.events[ev_id].available_seats == 6

    # Bob cannot see Alice's booking in /me or cancel Alice's booking
    bob_history = client.get("/api/bookings/me", headers=bob_h)
    assert bob_history.status_code == 200
    assert bob_history.json()["total"] == 0

    bob_cancel = client.post(f"/api/bookings/{booking_id}/cancel", headers=bob_h)
    assert bob_cancel.status_code == 403
    assert bob_cancel.json()["error"]["code"] == "BOOKING_OWNERSHIP_REQUIRED"
    assert store.events[ev_id].available_seats == 6

    # Simulated DB failure during cancellation rolls back status and seat restoration
    store.fail_on_next_audit = True
    with pytest.raises(RuntimeError, match="Simulated database failure"):
        client.post(f"/api/bookings/{booking_id}/cancel", headers=alice_h)
    assert store.bookings[UUID(booking_id)].status == BookingStatus.CONFIRMED
    assert store.events[ev_id].available_seats == 6

    # Successful cancellation restores seats
    cancelled = client.post(f"/api/bookings/{booking_id}/cancel", headers=alice_h)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
    assert cancelled.json()["cancelled_at"] is not None
    assert store.events[ev_id].available_seats == 10

    # Double cancellation rejected without restoring seats twice
    double_cancel = client.post(f"/api/bookings/{booking_id}/cancel", headers=alice_h)
    assert double_cancel.status_code == 409
    assert double_cancel.json()["error"]["code"] == "BOOKING_ALREADY_CANCELLED"
    assert store.events[ev_id].available_seats == 10

    # Cannot cancel after event has started
    second_book = client.post(
        f"/api/events/{ev_id}/book",
        json={"tickets": 2, "seat_numbers": [1, 2]},
        headers=alice_h,
    ).json()
    bookings_ctx["now_ref"][0] = store.events[ev_id].start_datetime + timedelta(minutes=1)
    late_cancel = client.post(f"/api/bookings/{second_book['id']}/cancel", headers=alice_h)
    assert late_cancel.status_code == 409
    assert late_cancel.json()["error"]["code"] == "EVENT_ALREADY_STARTED"


@pytest.mark.integration
def test_assigned_seats_are_required_exclusive_and_released(bookings_ctx: dict[str, Any]) -> None:
    client = bookings_ctx["client"]
    path = f"/api/events/{bookings_ctx['future_event'].id}"
    h = bookings_ctx["alice_headers"]
    for bad in [None, [], [1, 1], [True], ["1"], [0]]:
        data = (
            {"tickets": len(bad or [1]), "seat_numbers": bad} if bad is not None else {"tickets": 1}
        )
        assert client.post(path + "/book", headers=h, json=data).status_code == 422

    def reserve(seats: list[int], key: str) -> Any:
        return client.post(
            path + "/book",
            headers={**h, "Idempotency-Key": key},
            json={"tickets": len(seats), "seat_numbers": seats},
        )

    assert reserve([11], "outside-map").status_code == 409
    saved = reserve([10, 3], "first-request")
    assert saved.status_code == 201
    assert saved.json()["seat_numbers"] == [3, 10]
    assert reserve([3, 10], "first-request").status_code == 200
    assert reserve([3, 9], "first-request").status_code == 409
    assert reserve([3, 5], "other-request").status_code == 409
    assert client.get(path + "/seats", headers=h).json()["occupied"] == [3, 10]
    assert (
        client.put(path, headers=bookings_ctx["admin_headers"], json={"total_seats": 9}).status_code
        == 409
    )
    assert client.post(f"/api/bookings/{saved.json()['id']}/cancel", headers=h).status_code == 200
    assert client.get(path + "/seats", headers=h).json()["occupied"] == []
    assert reserve([3, 5], "other-request").status_code == 201
