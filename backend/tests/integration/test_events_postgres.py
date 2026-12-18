from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.database import get_db
from app.main import create_app
from app.models import Booking, User
from app.models.enums import BookingStatus, UserRole
from app.utils.clock import utc_now
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


@pytest.mark.postgres
def test_events_endpoints_end_to_end_against_postgres() -> None:
    """Verify full event CRUD, search, add-seats, and deletion policy against PostgreSQL."""
    settings = get_settings()
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        engine.dispose()
        pytest.fail(f"PostgreSQL server is required for event PostgreSQL integration tests: {exc}")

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
        admin = User(
            id=uuid4(),
            full_name="PG Admin",
            email=f"pg-admin-{uuid4().hex[:6]}@eventra.dev",
            password_hash=hash_password("AdminPass!2026"),
            role=UserRole.ADMIN,
        )
        session.add(admin)
        session.flush()

        app = create_app(settings_override=settings)
        app.dependency_overrides[get_db] = lambda: session
        token = create_access_token(admin.id, admin.role, settings)
        headers = {"Authorization": f"Bearer {token}"}

        with TestClient(app) as client:
            start = utc_now() + timedelta(days=5)
            created = client.post(
                "/api/events",
                json={
                    "event_code": f"PG-{uuid4().hex[:6].upper()}",
                    "name": "Postgres Integration Conf",
                    "description": "Real PG test",
                    "venue": "Bengaluru",
                    "category": "Technology",
                    "start_datetime": start.isoformat(),
                    "end_datetime": (start + timedelta(hours=4)).isoformat(),
                    "ticket_price": "99.99",
                    "total_seats": 40,
                },
                headers=headers,
            )
            assert created.status_code == 201
            event_id = created.json()["id"]

            listed = client.get("/api/events/search?name=Postgres", headers=headers)
            assert listed.status_code == 200
            assert listed.json()["total"] >= 1

            added = client.post(
                f"/api/events/{event_id}/add-seats",
                json={"additional_seats": 10},
                headers=headers,
            )
            assert added.status_code == 200
            assert added.json()["total_seats"] == 50

            booking = Booking(
                id=uuid4(),
                booking_reference=f"BK-{uuid4().hex[:8].upper()}",
                user_id=admin.id,
                event_id=created.json()["id"],
                ticket_quantity=1,
                unit_price=Decimal("99.99"),
                total_price=Decimal("99.99"),
                status=BookingStatus.CONFIRMED,
            )
            session.add(booking)
            session.flush()

            blocked_del = client.delete(f"/api/events/{event_id}", headers=headers)
            assert blocked_del.status_code == 409
    finally:
        session.close()
        if outer_tx.is_active:
            outer_tx.rollback()
        connection.close()
        engine.dispose()
