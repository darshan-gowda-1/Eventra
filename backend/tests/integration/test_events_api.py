from collections.abc import Generator
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest
from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_password
from app.dependencies.services import get_auth_service, get_event_service
from app.main import create_app
from app.models import AuditLog, Booking, Event, RefreshTokenSession, User
from app.models.enums import BookingStatus, UserRole
from app.schemas.event import EventSearchParams
from app.services.auth_service import AuthService
from app.services.event_service import EventService
from app.utils.clock import utc_now
from fastapi.testclient import TestClient


class InMemoryUoW:
    def __enter__(self) -> "InMemoryUoW":
        return self

    def __exit__(self, exc_type: Any, _exc: Any, _tb: Any) -> None:
        return None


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


class InMemoryAuditRepo:
    def __init__(self) -> None:
        self.entries: list[AuditLog] = []

    def add(self, entry: AuditLog) -> None:
        self.entries.append(entry)


class InMemoryEventRepo:
    def __init__(self) -> None:
        self.items: dict[UUID, Event] = {}

    def get_by_id(self, event_id: UUID) -> Event | None:
        return self.items.get(event_id)

    def get_by_id_for_update(self, event_id: UUID) -> Event | None:
        return self.items.get(event_id)

    def get_by_code(self, event_code: str) -> Event | None:
        normalized = event_code.strip().upper()
        return next((e for e in self.items.values() if e.event_code == normalized), None)

    def add(self, event: Event) -> None:
        if event.created_at is None:
            event.created_at = utc_now()
        if event.updated_at is None:
            event.updated_at = utc_now()
        self.items[event.id] = event

    def delete(self, event: Event) -> None:
        self.items.pop(event.id, None)

    def search(self, params: EventSearchParams, now: datetime) -> tuple[list[Event], int]:
        filtered = list(self.items.values())
        if not params.include_past:
            filtered = [e for e in filtered if e.start_datetime > now]
        if params.name:
            needle = params.name.lower()
            filtered = [e for e in filtered if needle in e.name.lower()]
        if params.venue:
            needle = params.venue.lower()
            filtered = [e for e in filtered if needle in e.venue.lower()]
        if params.category:
            cat = params.category.lower()
            filtered = [e for e in filtered if e.category.lower() == cat]
        if params.start_date is not None:
            filtered = [e for e in filtered if e.start_datetime >= params.start_date]
        if params.end_date is not None:
            filtered = [e for e in filtered if e.start_datetime <= params.end_date]
        if params.min_price is not None:
            filtered = [e for e in filtered if e.ticket_price >= params.min_price]
        if params.max_price is not None:
            filtered = [e for e in filtered if e.ticket_price <= params.max_price]

        reverse = params.sort_order == "desc"
        filtered.sort(
            key=lambda e: (getattr(e, params.sort_by), e.id),
            reverse=reverse,
        )
        total = len(filtered)
        offset = (params.page - 1) * params.page_size
        return filtered[offset : offset + params.page_size], total


class InMemoryBookingRepo:
    def __init__(self) -> None:
        self.bookings: list[Booking] = []

    def assigned_numbers(self, event_id: UUID) -> set[int]:
        return {
            n
            for b in self.bookings
            if b.event_id == event_id and b.status.value == "CONFIRMED"
            for n in (b.seat_numbers or [])
        }

    def exists_for_event(self, event_id: UUID) -> bool:
        return any(b.event_id == event_id for b in self.bookings)


@pytest.fixture()
def events_ctx() -> Generator[dict[str, Any], None, None]:
    settings = Settings(
        app_env="test",
        jwt_secret_key="events-test-jwt-secret-key-32-bytes-minimum!",
    )
    now_ref = [utc_now()]

    user_repo = InMemoryUserRepo()
    event_repo = InMemoryEventRepo()
    booking_repo = InMemoryBookingRepo()
    audit_repo = InMemoryAuditRepo()

    admin = User(
        id=uuid4(),
        full_name="Admin User",
        email="admin@eventra.dev",
        password_hash=hash_password("AdminPass!2026"),
        role=UserRole.ADMIN,
        created_at=now_ref[0],
        updated_at=now_ref[0],
    )
    customer = User(
        id=uuid4(),
        full_name="Customer User",
        email="customer@eventra.dev",
        password_hash=hash_password("CustPass!2026"),
        role=UserRole.CUSTOMER,
        created_at=now_ref[0],
        updated_at=now_ref[0],
    )
    user_repo.add(admin)
    user_repo.add(customer)

    admin_token = create_access_token(admin.id, admin.role, settings, now=now_ref[0])
    customer_token = create_access_token(customer.id, customer.role, settings, now=now_ref[0])

    app = create_app(settings_override=settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_auth_service] = lambda: AuthService(
        user_repo=user_repo,
        refresh_token_repo=InMemoryRefreshRepo(),
        audit_repo=audit_repo,
        uow_factory=InMemoryUoW,
        settings=settings,
        clock=lambda: now_ref[0],
    )
    app.dependency_overrides[get_event_service] = lambda: EventService(
        event_repo=event_repo,
        booking_repo=booking_repo,
        audit_repo=audit_repo,
        uow_factory=InMemoryUoW,
        clock=lambda: now_ref[0],
    )

    with TestClient(app) as client:
        yield {
            "client": client,
            "admin": admin,
            "customer": customer,
            "admin_headers": {"Authorization": f"Bearer {admin_token}"},
            "customer_headers": {"Authorization": f"Bearer {customer_token}"},
            "event_repo": event_repo,
            "booking_repo": booking_repo,
            "now_ref": now_ref,
        }


def _sample_event_payload(
    now: datetime,
    code: str = "TECH-2026",
    days_ahead: int = 10,
    price: str = "120.50",
    seats: int = 100,
    venue: str = "Bengaluru Hub",
    category: str = "Technology",
    name: str = "Cloud Craft Conf",
) -> dict[str, Any]:
    start = now + timedelta(days=days_ahead)
    end = start + timedelta(hours=5)
    return {
        "event_code": code,
        "name": name,
        "description": "Hands-on software craftsmanship conference",
        "venue": venue,
        "category": category,
        "start_datetime": start.isoformat(),
        "end_datetime": end.isoformat(),
        "ticket_price": price,
        "total_seats": seats,
        "image_url": "https://cdn.example.com/tech-2026.png",
    }


@pytest.mark.integration
def test_all_event_endpoints_require_authentication(events_ctx: dict[str, Any]) -> None:
    client: TestClient = events_ctx["client"]
    now = events_ctx["now_ref"][0]
    event_id = uuid4()

    assert client.get("/api/events").status_code == 401
    assert client.get("/api/events/search").status_code == 401
    assert client.get(f"/api/events/{event_id}").status_code == 401
    assert client.post("/api/events", json=_sample_event_payload(now)).status_code == 401
    assert client.put(f"/api/events/{event_id}", json={"name": "X"}).status_code == 401
    assert client.delete(f"/api/events/{event_id}").status_code == 401
    assert (
        client.post(f"/api/events/{event_id}/add-seats", json={"additional_seats": 5}).status_code
        == 401
    )


@pytest.mark.integration
def test_customer_cannot_mutate_events_but_can_list_search_and_view(
    events_ctx: dict[str, Any],
) -> None:
    client: TestClient = events_ctx["client"]
    now = events_ctx["now_ref"][0]
    admin_h = events_ctx["admin_headers"]
    cust_h = events_ctx["customer_headers"]

    created = client.post("/api/events", json=_sample_event_payload(now), headers=admin_h)
    assert created.status_code == 201
    event_id = created.json()["id"]

    # Customer blocked on mutations
    assert (
        client.post(
            "/api/events", json=_sample_event_payload(now, code="C2"), headers=cust_h
        ).status_code
        == 403
    )
    assert (
        client.put(f"/api/events/{event_id}", json={"name": "Hacked"}, headers=cust_h).status_code
        == 403
    )
    assert client.delete(f"/api/events/{event_id}", headers=cust_h).status_code == 403
    assert (
        client.post(
            f"/api/events/{event_id}/add-seats", json={"additional_seats": 10}, headers=cust_h
        ).status_code
        == 403
    )
    assert client.get("/api/events?include_past=true", headers=cust_h).status_code == 403

    # Customer allowed on reads
    assert client.get("/api/events", headers=cust_h).status_code == 200
    assert client.get("/api/events/search?name=Cloud", headers=cust_h).status_code == 200
    assert client.get(f"/api/events/{event_id}", headers=cust_h).status_code == 200


@pytest.mark.integration
def test_admin_create_duplicate_code_and_date_rules(events_ctx: dict[str, Any]) -> None:
    client: TestClient = events_ctx["client"]
    now = events_ctx["now_ref"][0]
    admin_h = events_ctx["admin_headers"]

    resp = client.post(
        "/api/events", json=_sample_event_payload(now, code="  evt-dup "), headers=admin_h
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["event_code"] == "EVT-DUP"
    assert data["available_seats"] == 100
    assert data["total_seats"] == 100
    assert data["ticket_price"] == "120.50"

    dup = client.post(
        "/api/events", json=_sample_event_payload(now, code="EVT-DUP"), headers=admin_h
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "EVENT_CODE_ALREADY_EXISTS"

    # Past start date -> 400 invalid business operation
    past_payload = _sample_event_payload(now, code="PAST-1", days_ahead=-1)
    past = client.post("/api/events", json=past_payload, headers=admin_h)
    assert past.status_code == 400
    assert past.json()["error"]["code"] == "INVALID_EVENT_DATES"

    # end <= start -> 422
    bad_range = _sample_event_payload(now, code="RANGE-1")
    bad_range["end_datetime"] = bad_range["start_datetime"]
    assert client.post("/api/events", json=bad_range, headers=admin_h).status_code == 422


@pytest.mark.integration
def test_list_excludes_past_events_and_search_filters_and_paginates(
    events_ctx: dict[str, Any],
) -> None:
    client: TestClient = events_ctx["client"]
    now = events_ctx["now_ref"][0]
    admin_h = events_ctx["admin_headers"]
    cust_h = events_ctx["customer_headers"]
    event_repo: InMemoryEventRepo = events_ctx["event_repo"]

    # Insert one past event directly in repo
    past_event = Event(
        id=uuid4(),
        event_code="OLD-2025",
        name="Past Summit",
        description="Old",
        venue="Mumbai",
        category="Technology",
        start_datetime=now - timedelta(days=5),
        end_datetime=now - timedelta(days=5, hours=-3),
        ticket_price=Decimal("25.00"),
        total_seats=50,
        available_seats=50,
    )
    event_repo.add(past_event)

    # Create 3 upcoming events via API
    client.post(
        "/api/events",
        json=_sample_event_payload(
            now,
            code="UP-1",
            days_ahead=3,
            price="40.00",
            venue="Bengaluru Hall",
            category="Music",
            name="Indie Night",
        ),
        headers=admin_h,
    )
    client.post(
        "/api/events",
        json=_sample_event_payload(
            now,
            code="UP-2",
            days_ahead=6,
            price="150.00",
            venue="Pune Center",
            category="Technology",
            name="Python Conf",
        ),
        headers=admin_h,
    )
    client.post(
        "/api/events",
        json=_sample_event_payload(
            now,
            code="UP-3",
            days_ahead=9,
            price="90.00",
            venue="Bengaluru Arena",
            category="Technology",
            name="Python Workshop",
        ),
        headers=admin_h,
    )

    # Default listing excludes past event
    listing = client.get("/api/events", headers=cust_h)
    assert listing.status_code == 200
    assert listing.json()["total"] == 3
    codes = [item["event_code"] for item in listing.json()["items"]]
    assert codes == ["UP-1", "UP-2", "UP-3"]

    # Admin can include past
    admin_all = client.get("/api/events?include_past=true", headers=admin_h)
    assert admin_all.status_code == 200
    assert admin_all.json()["total"] == 4

    # Search by name + venue + category + price range + date range
    d_from = (now + timedelta(days=5)).date().isoformat()
    d_to = (now + timedelta(days=10)).date().isoformat()
    search_resp = client.get(
        "/api/events/search",
        params={
            "name": "python",
            "venue": "bengaluru",
            "category": "technology",
            "min_price": "80",
            "max_price": "160",
            "start_date": d_from,
            "end_date": d_to,
        },
        headers=cust_h,
    )
    assert search_resp.status_code == 200
    assert search_resp.json()["total"] == 1
    assert search_resp.json()["items"][0]["event_code"] == "UP-3"

    # Pagination + stable sorting by price desc
    p1 = client.get(
        "/api/events/search?sort_by=ticket_price&sort_order=desc&page=1&page_size=2", headers=cust_h
    )
    p2 = client.get(
        "/api/events/search?sort_by=ticket_price&sort_order=desc&page=2&page_size=2", headers=cust_h
    )
    assert [i["event_code"] for i in p1.json()["items"]] == ["UP-2", "UP-3"]
    assert [i["event_code"] for i in p2.json()["items"]] == ["UP-1"]
    assert p1.json()["total_pages"] == 2


@pytest.mark.integration
def test_put_update_preserves_omitted_fields_and_protects_committed_seats(
    events_ctx: dict[str, Any],
) -> None:
    client: TestClient = events_ctx["client"]
    now = events_ctx["now_ref"][0]
    admin_h = events_ctx["admin_headers"]
    event_repo: InMemoryEventRepo = events_ctx["event_repo"]

    created = client.post(
        "/api/events",
        json=_sample_event_payload(now, code="UPD-1", seats=100, price="50.00"),
        headers=admin_h,
    ).json()
    event_id = UUID(created["id"])

    # Simulate 30 committed seats
    event_repo.items[event_id].available_seats = 70

    # Partial update only changes venue -> other fields stay intact
    partial = client.put(
        f"/api/events/{event_id}",
        json={"venue": "Hyderabad Expo"},
        headers=admin_h,
    )
    assert partial.status_code == 200
    assert partial.json()["venue"] == "Hyderabad Expo"
    assert partial.json()["name"] == "Cloud Craft Conf"
    assert partial.json()["total_seats"] == 100
    assert partial.json()["available_seats"] == 70

    # Reducing total_seats below committed 30 -> 409 Conflict
    too_low = client.put(
        f"/api/events/{event_id}",
        json={"total_seats": 29},
        headers=admin_h,
    )
    assert too_low.status_code == 409
    assert too_low.json()["error"]["code"] == "INVALID_SEAT_REDUCTION"

    # Raising total_seats to 120 adjusts available_seats to 90 (120 - 30)
    raised = client.put(
        f"/api/events/{event_id}",
        json={"total_seats": 120},
        headers=admin_h,
    )
    assert raised.status_code == 200
    assert raised.json()["total_seats"] == 120
    assert raised.json()["available_seats"] == 90


@pytest.mark.integration
def test_add_seats_and_safe_deletion_policy(events_ctx: dict[str, Any]) -> None:
    client: TestClient = events_ctx["client"]
    now = events_ctx["now_ref"][0]
    admin_h = events_ctx["admin_headers"]
    booking_repo: InMemoryBookingRepo = events_ctx["booking_repo"]

    e1 = client.post(
        "/api/events", json=_sample_event_payload(now, code="DEL-FREE", seats=50), headers=admin_h
    ).json()
    e2 = client.post(
        "/api/events", json=_sample_event_payload(now, code="DEL-BOOKED", seats=50), headers=admin_h
    ).json()

    # Add seats
    added = client.post(
        f"/api/events/{e1['id']}/add-seats",
        json={"additional_seats": 25},
        headers=admin_h,
    )
    assert added.status_code == 200
    assert added.json()["total_seats"] == 75
    assert added.json()["available_seats"] == 75

    # Invalid add_seats -> 422
    assert (
        client.post(
            f"/api/events/{e1['id']}/add-seats", json={"additional_seats": 0}, headers=admin_h
        ).status_code
        == 422
    )

    # Delete unbooked event -> 204
    deleted = client.delete(f"/api/events/{e1['id']}", headers=admin_h)
    assert deleted.status_code == 204
    assert client.get(f"/api/events/{e1['id']}", headers=admin_h).status_code == 404

    # Event with existing booking -> 409 Conflict (historical data preserved)
    booking_repo.bookings.append(
        Booking(
            id=uuid4(),
            booking_reference="BK-TEST-01",
            user_id=events_ctx["customer"].id,
            event_id=UUID(e2["id"]),
            ticket_quantity=2,
            unit_price=Decimal("120.50"),
            total_price=Decimal("241.00"),
            status=BookingStatus.CONFIRMED,
            booked_at=now,
        )
    )
    blocked = client.delete(f"/api/events/{e2['id']}", headers=admin_h)
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "EVENT_HAS_BOOKINGS"
