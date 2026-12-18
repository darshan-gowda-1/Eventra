"""End-to-end Uvicorn server runner for Playwright verification.

When EVENTRA_E2E_USE_POSTGRES=1 is set, this boots the unmodified PostgreSQL
FastAPI application and expects migrations + PostgreSQL to be available.
When PostgreSQL is not available locally, it boots the real FastAPI routers,
Pydantic validation, Argon2id/JWT security, and domain services wired to
thread-safe locking test repositories so full-stack browser E2E suites can
exercise real HTTP, cookies, RBAC, and concurrency lock behavior.
"""

from __future__ import annotations

import os
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from decimal import Decimal
from threading import RLock
from typing import Any
from uuid import UUID

import uvicorn
from app.api.health import get_db_health_checker
from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowRateLimiter, get_auth_rate_limiter
from app.core.security import hash_password
from app.database import SessionLocal, get_db, transaction_scope
from app.dependencies.services import (
    get_admin_service,
    get_auth_service,
    get_booking_service,
    get_event_service,
)
from app.main import create_app
from app.models.audit_log import AuditLog
from app.models.booking import Booking
from app.models.enums import BookingStatus, UserRole
from app.models.event import Event
from app.models.refresh_token_session import RefreshTokenSession
from app.models.user import User
from app.schemas.event import EventSearchParams
from app.services.admin_service import AdminService
from app.services.auth_service import AuthService
from app.services.booking_service import BookingService
from app.services.event_service import EventService
from app.utils.clock import utc_now
from fastapi import FastAPI


class _HarnessStore:
    def __init__(self) -> None:
        self.lock = RLock()
        self.users: dict[UUID, User] = {}
        self.refresh_sessions: dict[str, RefreshTokenSession] = {}
        self.events: dict[UUID, Event] = {}
        self.bookings: dict[UUID, Booking] = {}
        self.audit_logs: list[AuditLog] = []
        self._seed()

    def _seed(self) -> None:
        now = utc_now()
        admin = User(
            id=UUID("11111111-1111-4111-8111-111111111111"),
            full_name="Maya Operations",
            email="admin@eventra.dev",
            password_hash=hash_password("AdminPass!2026"),
            role=UserRole.ADMIN,
            created_at=now,
            updated_at=now,
        )
        cust1 = User(
            id=UUID("22222222-2222-4222-8222-222222222222"),
            full_name="Aarav Customer",
            email="customer@eventra.dev",
            password_hash=hash_password("CustomerPass!2026"),
            role=UserRole.CUSTOMER,
            created_at=now,
            updated_at=now,
        )
        cust2 = User(
            id=UUID("33333333-3333-4333-8333-333333333333"),
            full_name="Neha Concurrent",
            email="customer2@eventra.dev",
            password_hash=hash_password("CustomerPass!2026"),
            role=UserRole.CUSTOMER,
            created_at=now,
            updated_at=now,
        )
        self.users[admin.id] = admin
        self.users[cust1.id] = cust1
        self.users[cust2.id] = cust2

        seed_events = [
            Event(
                id=UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1"),
                event_code="TECH-CONF-2027",
                name="Cloud Architecture Summit",
                description="Full-day systems design & modular monolith engineering conference.",
                venue="Bengaluru International Convention Centre",
                category="Technology",
                start_datetime=now + timedelta(days=14),
                end_datetime=now + timedelta(days=14, hours=8),
                ticket_price=Decimal("149.50"),
                total_seats=80,
                available_seats=50,
                image_url=None,
                created_at=now,
                updated_at=now,
            ),
            Event(
                id=UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa2"),
                event_code="JAZZ-NIGHT-2027",
                name="Midnight Acoustic Jazz",
                description="Intimate brass and piano residency under dark acoustic lighting.",
                venue="Mumbai Royal Opera House",
                category="Music",
                start_datetime=now + timedelta(days=20),
                end_datetime=now + timedelta(days=20, hours=3),
                ticket_price=Decimal("65.00"),
                total_seats=60,
                available_seats=40,
                image_url=None,
                created_at=now,
                updated_at=now,
            ),
            Event(
                id=UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa3"),
                event_code="DESIGN-LAB-2027",
                name="Spatial Design Workshop",
                description="Hands-on typography, accessibility contrast, and motion craft.",
                venue="Pune Design Forum",
                category="Design",
                start_datetime=now + timedelta(days=30),
                end_datetime=now + timedelta(days=30, hours=6),
                ticket_price=Decimal("95.00"),
                total_seats=30,
                available_seats=30,
                image_url=None,
                created_at=now,
                updated_at=now,
            ),
            Event(
                id=UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa4"),
                event_code="LAST-SEAT-2027",
                name="Final Seat Founders Roundtable",
                description="Ten founders discuss hiring, funding and finding new customers.",
                venue="Bengaluru Indiranagar Studio",
                category="Community",
                start_datetime=now + timedelta(days=25),
                end_datetime=now + timedelta(days=25, hours=2),
                ticket_price=Decimal("250.00"),
                total_seats=10,
                available_seats=1,
                image_url=None,
                created_at=now,
                updated_at=now,
            ),
        ]
        for ev in seed_events:
            self.events[ev.id] = ev


class _UserRepo:
    def __init__(self, store: _HarnessStore) -> None:
        self._store = store

    def get_by_id(self, user_id: UUID) -> User | None:
        with self._store.lock:
            return self._store.users.get(user_id)

    def get_by_email(self, email: str) -> User | None:
        norm = email.strip().lower()
        with self._store.lock:
            return next((u for u in self._store.users.values() if u.email == norm), None)

    def add(self, user: User) -> None:
        with self._store.lock:
            self._store.users[user.id] = user


class _RefreshRepo:
    def __init__(self, store: _HarnessStore) -> None:
        self._store = store

    def add(self, session_record: RefreshTokenSession) -> None:
        with self._store.lock:
            self._store.refresh_sessions[session_record.token_hash] = session_record

    def get_by_token_hash(self, token_hash: str) -> RefreshTokenSession | None:
        with self._store.lock:
            return self._store.refresh_sessions.get(token_hash)

    def revoke(self, session_record: RefreshTokenSession, revoked_at: datetime) -> None:
        with self._store.lock:
            session_record.revoked_at = revoked_at

    def revoke_all_for_user(self, user_id: UUID, revoked_at: datetime) -> None:
        with self._store.lock:
            for item in self._store.refresh_sessions.values():
                if item.user_id == user_id and item.revoked_at is None:
                    item.revoked_at = revoked_at


class _AuditRepo:
    def __init__(self, store: _HarnessStore) -> None:
        self._store = store

    def add(self, entry: AuditLog) -> None:
        with self._store.lock:
            self._store.audit_logs.append(entry)


class _EventRepo:
    def __init__(self, store: _HarnessStore) -> None:
        self._store = store

    def get_by_id(self, event_id: UUID) -> Event | None:
        with self._store.lock:
            return self._store.events.get(event_id)

    def get_by_id_for_update(self, event_id: UUID) -> Event | None:
        with self._store.lock:
            return self._store.events.get(event_id)

    def get_by_code(self, event_code: str) -> Event | None:
        norm = event_code.strip().upper()
        with self._store.lock:
            return next((e for e in self._store.events.values() if e.event_code == norm), None)

    def add(self, event: Event) -> None:
        with self._store.lock:
            self._store.events[event.id] = event

    def delete(self, event: Event) -> None:
        with self._store.lock:
            self._store.events.pop(event.id, None)

    def search(self, params: EventSearchParams, now: datetime) -> tuple[list[Event], int]:
        with self._store.lock:
            items = list(self._store.events.values())
            if not params.include_past:
                items = [e for e in items if e.start_datetime > now]
            if params.name:
                q = params.name.lower()
                items = [e for e in items if q in e.name.lower()]
            if params.venue:
                q = params.venue.lower()
                items = [e for e in items if q in e.venue.lower()]
            if params.category:
                q = params.category.lower()
                items = [e for e in items if q == e.category.lower()]
            if params.start_date:
                items = [e for e in items if e.start_datetime >= params.start_date]
            if params.end_date:
                items = [e for e in items if e.start_datetime <= params.end_date]
            if params.min_price is not None:
                items = [e for e in items if e.ticket_price >= params.min_price]
            if params.max_price is not None:
                items = [e for e in items if e.ticket_price <= params.max_price]

            reverse = params.sort_order == "desc"
            items.sort(
                key=lambda e: (getattr(e, params.sort_by), str(e.id)),
                reverse=reverse,
            )
            total = len(items)
            offset = (params.page - 1) * params.page_size
            return items[offset : offset + params.page_size], total


class _BookingRepo:
    def __init__(self, store: _HarnessStore) -> None:
        self._store = store

    def assigned_numbers(self, event_id: UUID) -> set[int]:
        return {
            n
            for b in self._store.bookings.values()
            if b.event_id == event_id and b.status.value == "CONFIRMED"
            for n in (b.seat_numbers or [])
        }

    def exists_for_event(self, event_id: UUID) -> bool:
        with self._store.lock:
            return any(b.event_id == event_id for b in self._store.bookings.values())

    def get_by_id(self, booking_id: UUID) -> Booking | None:
        with self._store.lock:
            return self._store.bookings.get(booking_id)

    def get_by_id_for_update(self, booking_id: UUID) -> Booking | None:
        with self._store.lock:
            return self._store.bookings.get(booking_id)

    def get_by_idempotency_key(
        self,
        user_id: UUID,
        event_id: UUID,
        idempotency_key: str,
    ) -> Booking | None:
        with self._store.lock:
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
        with self._store.lock:
            booking.event = self._store.events[booking.event_id]
            booking.user = self._store.users[booking.user_id]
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
        with self._store.lock:
            items = [b for b in self._store.bookings.values() if b.user_id == user_id]
            if status is not None:
                items = [b for b in items if b.status == status]
            items.sort(key=lambda b: b.booked_at, reverse=True)
            total = len(items)
            offset = (page - 1) * page_size
            return items[offset : offset + page_size], total


class _AdminRepo:
    def __init__(self, store: _HarnessStore) -> None:
        self._store = store

    def get_analytics(
        self,
        now: datetime,
        start_date: datetime | None,
        end_date: datetime | None,
    ) -> dict[str, Any]:
        with self._store.lock:
            events = list(self._store.events.values())
            all_bookings = list(self._store.bookings.values())
            filtered = [
                b
                for b in all_bookings
                if (start_date is None or b.booked_at >= start_date)
                and (end_date is None or b.booked_at <= end_date)
            ]
            confirmed = [b for b in filtered if b.status == BookingStatus.CONFIRMED]
            cancelled = [b for b in filtered if b.status == BookingStatus.CANCELLED]

            daily: dict[str, dict[str, Any]] = defaultdict(
                lambda: {
                    "confirmed_bookings": 0,
                    "cancelled_bookings": 0,
                    "tickets_booked": 0,
                    "revenue": Decimal("0.00"),
                }
            )
            for b in filtered:
                day = b.booked_at.date().isoformat()
                if b.status == BookingStatus.CONFIRMED:
                    daily[day]["confirmed_bookings"] += 1
                    daily[day]["tickets_booked"] += b.ticket_quantity
                    daily[day]["revenue"] += b.total_price
                else:
                    daily[day]["cancelled_bookings"] += 1

            trends = [{"date": d, **daily[d]} for d in sorted(daily.keys())]
            tickets_by_ev: dict[UUID, tuple[int, Decimal]] = defaultdict(
                lambda: (0, Decimal("0.00"))
            )
            for b in confirmed:
                prev_t, prev_r = tickets_by_ev[b.event_id]
                tickets_by_ev[b.event_id] = (prev_t + b.ticket_quantity, prev_r + b.total_price)

            top_events = sorted(
                [
                    {
                        "event_id": ev.id,
                        "event_code": ev.event_code,
                        "name": ev.name,
                        "category": ev.category,
                        "confirmed_tickets": tickets_by_ev[ev.id][0],
                        "total_seats": ev.total_seats,
                        "available_seats": ev.available_seats,
                        "revenue": tickets_by_ev[ev.id][1],
                    }
                    for ev in events
                ],
                key=lambda row: (-row["confirmed_tickets"], -row["revenue"], row["name"]),
            )[:5]

            return {
                "total_events": len(events),
                "upcoming_events": sum(1 for e in events if e.start_datetime > now),
                "confirmed_bookings": len(confirmed),
                "cancelled_bookings": len(cancelled),
                "tickets_booked": sum(b.ticket_quantity for b in confirmed),
                "total_seats": sum(e.total_seats for e in events),
                "available_seats": sum(e.available_seats for e in events),
                "confirmed_revenue": sum((b.total_price for b in confirmed), Decimal("0.00")),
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
        with self._store.lock:
            items = list(self._store.bookings.values())
            if status is not None:
                items = [b for b in items if b.status == status]
            if event_id is not None:
                items = [b for b in items if b.event_id == event_id]
            if search:
                q = search.lower()
                items = [
                    b
                    for b in items
                    if q in b.booking_reference.lower()
                    or q in b.user.email.lower()
                    or q in b.user.full_name.lower()
                    or q in b.event.name.lower()
                    or q in b.event.event_code.lower()
                ]
            items.sort(key=lambda b: b.booked_at, reverse=True)
            total = len(items)
            offset = (page - 1) * page_size
            return items[offset : offset + page_size], total

    def list_audit_logs(
        self,
        action: str | None,
        entity_type: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[AuditLog], int]:
        with self._store.lock:
            items = list(self._store.audit_logs)
            if action:
                items = [a for a in items if a.action == action]
            if entity_type:
                items = [a for a in items if a.entity_type == entity_type]
            items.sort(key=lambda a: a.created_at, reverse=True)
            for item in items:
                item.actor = (
                    self._store.users.get(item.actor_user_id) if item.actor_user_id else None
                )
            total = len(items)
            offset = (page - 1) * page_size
            return items[offset : offset + page_size], total


def _seed_postgres_e2e_fixtures() -> None:
    sample = _HarnessStore()
    session = SessionLocal()
    try:
        with transaction_scope(session):
            for user in sample.users.values():
                if session.get(User, user.id) is None:
                    session.add(user)
            for event in sample.events.values():
                if session.get(Event, event.id) is None:
                    session.add(event)
    finally:
        session.close()


def build_e2e_app() -> FastAPI:
    settings = Settings(
        app_env="development",
        jwt_secret_key="e2e-verification-jwt-secret-key-at-least-32-chars",
        auth_rate_limit_requests=500,
    )
    e2e_limiter = SlidingWindowRateLimiter(max_requests=500, window_seconds=60)
    app = create_app(settings_override=settings)
    if os.getenv("EVENTRA_E2E_USE_POSTGRES") == "1":
        _seed_postgres_e2e_fixtures()
        app.dependency_overrides[get_settings] = lambda: settings
        app.dependency_overrides[get_auth_rate_limiter] = lambda: e2e_limiter
        return app

    store = _HarnessStore()

    @contextmanager
    def _uow() -> Iterator[None]:
        with store.lock:
            snap_users = dict(store.users)
            snap_sessions = dict(store.refresh_sessions)
            snap_events = {
                eid: (ev.total_seats, ev.available_seats, ev.event_code, ev.name)
                for eid, ev in store.events.items()
            }
            snap_event_ids = set(store.events.keys())
            snap_bookings = dict(store.bookings)
            snap_audit = list(store.audit_logs)
            try:
                yield
            except Exception:
                store.users = snap_users
                store.refresh_sessions = snap_sessions
                for eid in set(store.events.keys()) - snap_event_ids:
                    store.events.pop(eid, None)
                for eid, (tot, avail, code, name) in snap_events.items():
                    if eid in store.events:
                        ev = store.events[eid]
                        ev.total_seats = tot
                        ev.available_seats = avail
                        ev.event_code = code
                        ev.name = name
                store.bookings = snap_bookings
                store.audit_logs = snap_audit
                raise

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_auth_rate_limiter] = lambda: e2e_limiter
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_db_health_checker] = lambda: lambda: True
    app.dependency_overrides[get_auth_service] = lambda: AuthService(
        user_repo=_UserRepo(store),
        refresh_token_repo=_RefreshRepo(store),
        audit_repo=_AuditRepo(store),
        uow_factory=_uow,
        settings=settings,
        clock=utc_now,
    )
    app.dependency_overrides[get_event_service] = lambda: EventService(
        event_repo=_EventRepo(store),
        booking_repo=_BookingRepo(store),
        audit_repo=_AuditRepo(store),
        uow_factory=_uow,
        clock=utc_now,
    )
    app.dependency_overrides[get_booking_service] = lambda: BookingService(
        event_repo=_EventRepo(store),
        booking_repo=_BookingRepo(store),
        audit_repo=_AuditRepo(store),
        uow_factory=_uow,
        clock=utc_now,
    )
    app.dependency_overrides[get_admin_service] = lambda: AdminService(
        admin_repo=_AdminRepo(store),
        clock=utc_now,
    )
    return app


if __name__ == "__main__":
    uvicorn.run(build_e2e_app(), host="127.0.0.1", port=8000, log_level="warning")
