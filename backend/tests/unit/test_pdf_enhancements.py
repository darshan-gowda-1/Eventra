from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from app.core.config import Settings
from app.database import Base
from app.models.enums import BookingStatus, UserRole
from app.schemas.booking import BookingEventSummary, BookingResponse
from app.schemas.event import EventCreateRequest, EventResponse, EventUpdateRequest
from app.seed import build_seed_dataset
from app.services.auth_service import AuthService
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


def test_event_schemas_reject_unsafe_image_url_schemes() -> None:
    now = datetime.now(UTC)
    base_payload = {
        "event_code": "SAFE-IMG-01",
        "name": "Safe Image Event",
        "description": "Validates URL scheme",
        "venue": "Bengaluru Hall",
        "category": "Technology",
        "start_datetime": now + timedelta(days=5),
        "end_datetime": now + timedelta(days=5, hours=3),
        "ticket_price": Decimal("49.00"),
        "total_seats": 50,
    }

    with pytest.raises(ValidationError):
        EventCreateRequest(**base_payload, image_url="javascript:alert(1)")

    with pytest.raises(ValidationError):
        EventUpdateRequest(image_url="data:text/html,<script>alert(1)</script>")

    valid_http = EventCreateRequest(**base_payload, image_url="https://images.unsplash.com/photo-1")
    valid_rel = EventCreateRequest(**base_payload, image_url="/images/event-cover.jpg")
    assert valid_http.image_url == "https://images.unsplash.com/photo-1"
    assert valid_rel.image_url == "/images/event-cover.jpg"


def test_event_and_booking_responses_expose_computed_state_flags() -> None:
    now = datetime.now(UTC)
    sold_out_event = EventResponse(
        id=uuid4(),
        event_code="SOLD-OUT-1",
        name="Sold Out Show",
        description="",
        venue="Arena",
        category="Music",
        start_datetime=now + timedelta(days=2),
        end_datetime=now + timedelta(days=2, hours=2),
        ticket_price=Decimal("100.00"),
        total_seats=50,
        available_seats=0,
        image_url=None,
        created_at=now,
        updated_at=now,
    )
    assert sold_out_event.is_sold_out is True
    assert sold_out_event.has_started is False

    started_event = EventResponse(
        id=uuid4(),
        event_code="STARTED-1",
        name="Started Show",
        description="",
        venue="Arena",
        category="Music",
        start_datetime=now - timedelta(hours=1),
        end_datetime=now + timedelta(hours=2),
        ticket_price=Decimal("100.00"),
        total_seats=50,
        available_seats=10,
        image_url=None,
        created_at=now,
        updated_at=now,
    )
    assert started_event.is_sold_out is False
    assert started_event.has_started is True

    upcoming_summary = BookingEventSummary(
        id=uuid4(),
        event_code="UP-1",
        name="Upcoming",
        venue="Hall",
        category="Technology",
        start_datetime=now + timedelta(days=1),
        end_datetime=now + timedelta(days=1, hours=3),
    )
    past_summary = BookingEventSummary(
        id=uuid4(),
        event_code="PAST-1",
        name="Past",
        venue="Hall",
        category="Technology",
        start_datetime=now - timedelta(hours=2),
        end_datetime=now + timedelta(hours=1),
    )

    confirmed_upcoming = BookingResponse(
        id=uuid4(),
        booking_reference="EVT-AAA111",
        user_id=uuid4(),
        event_id=upcoming_summary.id,
        ticket_quantity=2,
        unit_price_snapshot=Decimal("50.00"),
        total_price=Decimal("100.00"),
        status=BookingStatus.CONFIRMED,
        booked_at=now,
        cancelled_at=None,
        event=upcoming_summary,
    )
    cancelled_upcoming = confirmed_upcoming.model_copy(
        update={"status": BookingStatus.CANCELLED, "cancelled_at": now}
    )
    confirmed_past = confirmed_upcoming.model_copy(update={"event": past_summary})

    assert confirmed_upcoming.can_cancel is True
    assert cancelled_upcoming.can_cancel is False
    assert confirmed_past.can_cancel is False


def test_seed_dataset_uses_real_images_and_includes_sold_out_and_past_events() -> None:
    _users, events = build_seed_dataset()
    now = datetime.now(UTC)

    assert all(event.image_url is None or "example.com" not in event.image_url for event in events)
    assert any(event.available_seats == 0 for event in events)
    assert any(event.start_datetime < now for event in events)


def test_admin_emails_environment_does_not_promote_public_registration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from contextlib import nullcontext

    from app.models.audit_log import AuditLog
    from app.models.refresh_token_session import RefreshTokenSession
    from app.models.user import User

    users_by_email: dict[str, User] = {}

    class FakeUserRepo:
        def get_by_email(self, email: str) -> User | None:
            return users_by_email.get(email.strip().lower())

        def get_by_id(self, user_id: object) -> User | None:
            return next((u for u in users_by_email.values() if u.id == user_id), None)

        def add(self, user: User) -> None:
            users_by_email[user.email.strip().lower()] = user

    class FakeRefreshRepo:
        def add(self, session: RefreshTokenSession) -> None:
            pass

        def get_by_token_hash(self, token_hash: str) -> RefreshTokenSession | None:
            return None

    class FakeAuditRepo:
        def add(self, entry: AuditLog) -> None:
            pass

    monkeypatch.setenv("ADMIN_EMAILS", "ops-lead@eventra.dev")
    settings = Settings(
        app_env="test", jwt_secret_key="test-jwt-secret-at-least-32-characters-long!"
    )
    service = AuthService(
        user_repo=FakeUserRepo(),
        refresh_token_repo=FakeRefreshRepo(),
        audit_repo=FakeAuditRepo(),
        uow_factory=nullcontext,
        settings=settings,
        clock=lambda: datetime.now(UTC),
    )
    allowlisted_user = service.register("Ops Lead", "OPS-LEAD@eventra.dev", "StrongPass!2026")
    customer_user = service.register("Normal User", "user@eventra.dev", "StrongPass!2026")
    assert allowlisted_user.role == UserRole.CUSTOMER
    assert customer_user.role == UserRole.CUSTOMER


def test_bootstrap_admin_is_idempotent_and_rejects_weak_password() -> None:
    from app.bootstrap_admin import bootstrap_admin_user
    from app.models.user import User

    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[User.__table__])
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    with session_factory() as session:
        with pytest.raises(ValueError):
            bootstrap_admin_user(
                session=session,
                email="prod-admin@eventra.dev",
                password="weak",
                full_name="Prod Admin",
            )

        created = bootstrap_admin_user(
            session=session,
            email="prod-admin@eventra.dev",
            password="ProdAdmin!2026Strong",
            full_name="Prod Admin",
        )
        assert created is True

        created_again = bootstrap_admin_user(
            session=session,
            email="prod-admin@eventra.dev",
            password="ProdAdmin!2026Strong",
            full_name="Prod Admin",
        )
        assert created_again is False
