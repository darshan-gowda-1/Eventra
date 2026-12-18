from collections.abc import Generator
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest
from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_password
from app.dependencies.services import get_admin_service, get_auth_service
from app.main import create_app
from app.models import AuditLog, Booking, Event, RefreshTokenSession, User
from app.models.enums import BookingStatus, UserRole
from app.services.admin_service import AdminService
from app.services.auth_service import AuthService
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

    def get_by_id(self, user_id: UUID) -> User | None:
        return self.by_id.get(user_id)

    def get_by_email(self, email: str) -> User | None:
        return next((u for u in self.by_id.values() if u.email == email.strip().lower()), None)

    def add(self, user: User) -> None:
        self.by_id[user.id] = user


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

    def list_paginated(
        self,
        action: str | None,
        entity_type: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[AuditLog], int]:
        filtered = list(self.entries)
        if action:
            filtered = [e for e in filtered if e.action.lower() == action.lower()]
        if entity_type:
            filtered = [e for e in filtered if e.entity_type.lower() == entity_type.lower()]
        filtered.sort(key=lambda e: (e.created_at, e.id), reverse=True)
        total = len(filtered)
        offset = (page - 1) * page_size
        return filtered[offset : offset + page_size], total


class InMemoryAdminReadRepo:
    def __init__(
        self,
        users: list[User],
        events: list[Event],
        bookings: list[Booking],
        audits: InMemoryAuditRepo,
    ) -> None:
        self.users = {u.id: u for u in users}
        self.events = {e.id: e for e in events}
        self.bookings = bookings
        self.audits = audits

    def get_analytics(
        self,
        now: datetime,
        start_date: datetime | None,
        end_date: datetime | None,
    ) -> dict[str, Any]:
        events_list = list(self.events.values())
        total_events = len(events_list)
        upcoming_events = sum(1 for e in events_list if e.start_datetime > now)
        total_seats = sum(e.total_seats for e in events_list)
        available_seats = sum(e.available_seats for e in events_list)

        confirmed_bookings = sum(1 for b in self.bookings if b.status == BookingStatus.CONFIRMED)
        cancelled_bookings = sum(1 for b in self.bookings if b.status == BookingStatus.CANCELLED)
        tickets_booked = sum(
            b.ticket_quantity for b in self.bookings if b.status == BookingStatus.CONFIRMED
        )
        confirmed_revenue = sum(
            (b.total_price for b in self.bookings if b.status == BookingStatus.CONFIRMED),
            Decimal("0.00"),
        )

        # Trends grouped by UTC date within range
        trend_map: dict[str, dict[str, Any]] = {}
        for b in self.bookings:
            if start_date and b.booked_at < start_date:
                continue
            if end_date and b.booked_at > end_date:
                continue
            day = b.booked_at.date().isoformat()
            bucket = trend_map.setdefault(
                day,
                {
                    "date": day,
                    "confirmed_bookings": 0,
                    "cancelled_bookings": 0,
                    "tickets_booked": 0,
                    "revenue": Decimal("0.00"),
                },
            )
            if b.status == BookingStatus.CONFIRMED:
                bucket["confirmed_bookings"] += 1
                bucket["tickets_booked"] += b.ticket_quantity
                bucket["revenue"] += b.total_price
            else:
                bucket["cancelled_bookings"] += 1

        trends = sorted(trend_map.values(), key=lambda x: x["date"])

        # Top events by confirmed tickets
        top_map: dict[UUID, dict[str, Any]] = {}
        for ev in events_list:
            top_map[ev.id] = {
                "event_id": ev.id,
                "event_code": ev.event_code,
                "name": ev.name,
                "category": ev.category,
                "confirmed_tickets": 0,
                "total_seats": ev.total_seats,
                "available_seats": ev.available_seats,
                "revenue": Decimal("0.00"),
            }
        for b in self.bookings:
            if b.status == BookingStatus.CONFIRMED and b.event_id in top_map:
                top_map[b.event_id]["confirmed_tickets"] += b.ticket_quantity
                top_map[b.event_id]["revenue"] += b.total_price

        top_events = sorted(
            top_map.values(),
            key=lambda x: (x["confirmed_tickets"], x["revenue"]),
            reverse=True,
        )[:5]

        return {
            "total_events": total_events,
            "upcoming_events": upcoming_events,
            "confirmed_bookings": confirmed_bookings,
            "cancelled_bookings": cancelled_bookings,
            "tickets_booked": tickets_booked,
            "total_seats": total_seats,
            "available_seats": available_seats,
            "confirmed_revenue": confirmed_revenue,
            "booking_trends": trends,
            "top_events": top_events,
        }

    def list_all_bookings(
        self,
        status: BookingStatus | None,
        event_id: UUID | None,
        search: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[Booking], int]:
        filtered = list(self.bookings)
        for b in filtered:
            b.user = self.users[b.user_id]
            b.event = self.events[b.event_id]
        if status is not None:
            filtered = [b for b in filtered if b.status == status]
        if event_id is not None:
            filtered = [b for b in filtered if b.event_id == event_id]
        if search:
            q = search.strip().lower()
            filtered = [
                b
                for b in filtered
                if q in b.booking_reference.lower()
                or q in b.user.email.lower()
                or q in b.user.full_name.lower()
                or q in b.event.name.lower()
                or q in b.event.event_code.lower()
            ]
        filtered.sort(key=lambda b: (b.booked_at, b.id), reverse=True)
        total = len(filtered)
        offset = (page - 1) * page_size
        return filtered[offset : offset + page_size], total

    def list_audit_logs(
        self,
        action: str | None,
        entity_type: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[AuditLog], int]:
        items, total = self.audits.list_paginated(action, entity_type, page, page_size)
        for entry in items:
            entry.actor_user = self.users.get(entry.actor_user_id) if entry.actor_user_id else None
        return items, total


@pytest.fixture()
def admin_ctx() -> Generator[dict[str, Any], None, None]:
    settings = Settings(
        app_env="test",
        jwt_secret_key="admin-test-jwt-secret-key-at-least-32-bytes!",
    )
    now = utc_now()
    user_repo = InMemoryUserRepo()
    audit_repo = InMemoryAuditRepo()

    admin = User(
        id=uuid4(),
        full_name="Platform Admin",
        email="admin@eventra.dev",
        password_hash=hash_password("AdminPass!2026"),
        role=UserRole.ADMIN,
        created_at=now,
        updated_at=now,
    )
    customer = User(
        id=uuid4(),
        full_name="Aarav Mehta",
        email="aarav@eventra.dev",
        password_hash=hash_password("CustPass!2026"),
        role=UserRole.CUSTOMER,
        created_at=now,
        updated_at=now,
    )
    user_repo.add(admin)
    user_repo.add(customer)

    ev_upcoming = Event(
        id=uuid4(),
        event_code="CRAFT-2027",
        name="Craftsmanship Summit",
        description="Engineering",
        venue="Bengaluru",
        category="Technology",
        start_datetime=now + timedelta(days=10),
        end_datetime=now + timedelta(days=10, hours=6),
        ticket_price=Decimal("100.00"),
        total_seats=50,
        available_seats=47,
        created_at=now,
        updated_at=now,
    )
    ev_past = Event(
        id=uuid4(),
        event_code="PAST-2025",
        name="Past Event",
        description="Past",
        venue="Pune",
        category="Music",
        start_datetime=now - timedelta(days=2),
        end_datetime=now - timedelta(days=2, hours=-2),
        ticket_price=Decimal("50.00"),
        total_seats=20,
        available_seats=20,
        created_at=now - timedelta(days=10),
        updated_at=now - timedelta(days=10),
    )

    bk_confirmed = Booking(
        id=uuid4(),
        booking_reference="EVT-CONF001",
        user_id=customer.id,
        event_id=ev_upcoming.id,
        ticket_quantity=3,
        unit_price=Decimal("100.00"),
        total_price=Decimal("300.00"),
        status=BookingStatus.CONFIRMED,
        booked_at=now - timedelta(hours=3),
        cancelled_at=None,
    )
    bk_cancelled = Booking(
        id=uuid4(),
        booking_reference="EVT-CANC001",
        user_id=customer.id,
        event_id=ev_upcoming.id,
        ticket_quantity=2,
        unit_price=Decimal("100.00"),
        total_price=Decimal("200.00"),
        status=BookingStatus.CANCELLED,
        booked_at=now - timedelta(days=1),
        cancelled_at=now - timedelta(hours=12),
    )

    audit_repo.add(
        AuditLog(
            id=uuid4(),
            actor_user_id=admin.id,
            action="EVENT_CREATED",
            entity_type="EVENT",
            entity_id=ev_upcoming.id,
            metadata_json={"event_code": "CRAFT-2027"},
            created_at=now - timedelta(days=1),
        )
    )
    audit_repo.add(
        AuditLog(
            id=uuid4(),
            actor_user_id=customer.id,
            action="BOOKING_CREATED",
            entity_type="BOOKING",
            entity_id=bk_confirmed.id,
            metadata_json={"ticket_quantity": 3},
            created_at=now - timedelta(hours=3),
        )
    )

    read_repo = InMemoryAdminReadRepo(
        users=[admin, customer],
        events=[ev_upcoming, ev_past],
        bookings=[bk_confirmed, bk_cancelled],
        audits=audit_repo,
    )

    app = create_app(settings_override=settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_auth_service] = lambda: AuthService(
        user_repo=user_repo,
        refresh_token_repo=InMemoryRefreshRepo(),
        audit_repo=audit_repo,
        uow_factory=InMemoryUoW,
        settings=settings,
        clock=utc_now,
    )
    app.dependency_overrides[get_admin_service] = lambda: AdminService(
        admin_repo=read_repo,
        clock=utc_now,
    )

    admin_token = create_access_token(admin.id, admin.role, settings)
    cust_token = create_access_token(customer.id, customer.role, settings)

    with TestClient(app) as client:
        yield {
            "client": client,
            "admin_headers": {"Authorization": f"Bearer {admin_token}"},
            "customer_headers": {"Authorization": f"Bearer {cust_token}"},
        }


@pytest.mark.integration
def test_admin_endpoints_reject_unauthenticated_and_customer_users(
    admin_ctx: dict[str, Any],
) -> None:
    client: TestClient = admin_ctx["client"]
    cust_h = admin_ctx["customer_headers"]

    for path in ("/api/admin/analytics", "/api/admin/bookings", "/api/admin/activity"):
        assert client.get(path).status_code == 401
        denied = client.get(path, headers=cust_h)
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "ADMIN_REQUIRED"


@pytest.mark.integration
def test_admin_analytics_returns_real_aggregations_trends_and_top_events(
    admin_ctx: dict[str, Any],
) -> None:
    client: TestClient = admin_ctx["client"]
    resp = client.get("/api/admin/analytics", headers=admin_ctx["admin_headers"])

    assert resp.status_code == 200
    data = resp.json()
    assert data["total_events"] == 2
    assert data["upcoming_events"] == 1
    assert data["confirmed_bookings"] == 1
    assert data["cancelled_bookings"] == 1
    assert data["tickets_booked"] == 3
    assert data["total_seats"] == 70
    assert data["available_seats"] == 67
    assert data["confirmed_revenue"] == "300.00"
    assert len(data["booking_trends"]) >= 1
    assert data["top_events"][0]["event_code"] == "CRAFT-2027"
    assert data["top_events"][0]["confirmed_tickets"] == 3


@pytest.mark.integration
def test_admin_bookings_and_activity_support_filtering_and_pagination(
    admin_ctx: dict[str, Any],
) -> None:
    client: TestClient = admin_ctx["client"]
    admin_h = admin_ctx["admin_headers"]

    all_bookings = client.get("/api/admin/bookings", headers=admin_h)
    assert all_bookings.status_code == 200
    assert all_bookings.json()["total"] == 2

    only_confirmed = client.get(
        "/api/admin/bookings?status=CONFIRMED&search=Aarav", headers=admin_h
    )
    assert only_confirmed.status_code == 200
    assert only_confirmed.json()["total"] == 1
    item = only_confirmed.json()["items"][0]
    assert item["booking_reference"] == "EVT-CONF001"
    assert item["customer"]["email"] == "aarav@eventra.dev"
    assert item["total_price"] == "300.00"

    activity = client.get("/api/admin/activity?entity_type=EVENT", headers=admin_h)
    assert activity.status_code == 200
    assert activity.json()["total"] == 1
    assert activity.json()["items"][0]["action"] == "EVENT_CREATED"
    assert activity.json()["items"][0]["actor_email"] == "admin@eventra.dev"
