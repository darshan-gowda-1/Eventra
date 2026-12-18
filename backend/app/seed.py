from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.core.security import hash_password
from app.database import SessionLocal, transaction_scope
from app.models import AuditLog, Event, User
from app.models.enums import UserRole
from app.utils.clock import utc_now

logger = get_logger(__name__)


def build_seed_dataset() -> tuple[list[User], list[Event]]:
    """Build deterministic development seed users and upcoming events."""
    now = utc_now().replace(minute=0, second=0, microsecond=0)

    users = [
        User(
            id=uuid.uuid4(),
            full_name="EVENTRA Platform Admin",
            email="admin@eventra.dev",
            password_hash=hash_password("AdminPass!2026"),
            role=UserRole.ADMIN,
        ),
        User(
            id=uuid.uuid4(),
            full_name="Aarav Mehta",
            email="aarav.mehta@eventra.dev",
            password_hash=hash_password("CustomerPass!2026"),
            role=UserRole.CUSTOMER,
        ),
        User(
            id=uuid.uuid4(),
            full_name="Diya Kulkarni",
            email="diya.kulkarni@eventra.dev",
            password_hash=hash_password("CustomerPass!2026"),
            role=UserRole.CUSTOMER,
        ),
    ]

    events = [
        Event(
            id=uuid.uuid4(),
            event_code="CRAFT-SUMMIT-2026",
            name="Software Craftsmanship Summit 2026",
            description="Full-day engineering summit covering TDD, clean architecture, and SQL.",
            venue="Bengaluru International Convention Centre",
            category="Technology",
            start_datetime=now + timedelta(days=14),
            end_datetime=now + timedelta(days=14, hours=8),
            ticket_price=Decimal("149.50"),
            total_seats=250,
            available_seats=250,
            image_url="https://images.unsplash.com/photo-1540575467063-178a50c2df87?auto=format&fit=crop&w=1200&q=80",
        ),
        Event(
            id=uuid.uuid4(),
            event_code="INDIE-NIGHTS-BLR",
            name="Indie Acoustic Nights Live",
            description="Evening showcase featuring independent acoustic ensembles.",
            venue="Indiranagar Amphitheatre, Bengaluru",
            category="Music",
            start_datetime=now + timedelta(days=21),
            end_datetime=now + timedelta(days=21, hours=4),
            ticket_price=Decimal("39.00"),
            total_seats=180,
            available_seats=180,
            image_url="https://images.unsplash.com/photo-1501281668745-f7f57925c3b4?auto=format&fit=crop&w=1200&q=80",
        ),
        Event(
            id=uuid.uuid4(),
            event_code="DESIGN-SYSTEMS-WORKSHOP",
            name="Accessible Design Systems Workshop",
            description="Hands-on workshop on Tailwind, WCAG AA patterns, and component APIs.",
            venue="Pune Innovation Hub",
            category="Design",
            start_datetime=now + timedelta(days=30),
            end_datetime=now + timedelta(days=30, hours=6),
            ticket_price=Decimal("79.99"),
            total_seats=60,
            available_seats=60,
            image_url="https://images.unsplash.com/photo-1515187029135-18ee286d815b?auto=format&fit=crop&w=1200&q=80",
        ),
        Event(
            id=uuid.uuid4(),
            event_code="OPEN-SOURCE-DAY-2026",
            name="Community Open Source Maintainers Day",
            description="Free community gathering for maintainers and first-time contributors.",
            venue="Hyderabad Civic Auditorium",
            category="Community",
            start_datetime=now + timedelta(days=45),
            end_datetime=now + timedelta(days=45, hours=5),
            ticket_price=Decimal("0.00"),
            total_seats=300,
            available_seats=300,
            image_url=None,
        ),
        Event(
            id=uuid.uuid4(),
            event_code="SYNTH-ARENA-SOLD-OUT",
            name="Midnight Synthwave Arena Tour",
            description="Sold-out electronic concert showcase demonstrating waitlist/sold-out UX.",
            venue="Mumbai Dome",
            category="Music",
            start_datetime=now + timedelta(days=10),
            end_datetime=now + timedelta(days=10, hours=4),
            ticket_price=Decimal("89.00"),
            total_seats=120,
            available_seats=0,
            image_url="https://images.unsplash.com/photo-1470229722913-7c0e2dbbafd3?auto=format&fit=crop&w=1200&q=80",
        ),
        Event(
            id=uuid.uuid4(),
            event_code="ARCHIVE-LEGACY-CONF-2026",
            name="Systems Reliability Retrospective",
            description=(
                "Archived past event validating upcoming-only filtering and started guards."
            ),
            venue="Chennai Trade Centre",
            category="Technology",
            start_datetime=now - timedelta(days=3),
            end_datetime=now - timedelta(days=3) + timedelta(hours=6),
            ticket_price=Decimal("59.00"),
            total_seats=100,
            available_seats=25,
            image_url=None,
        ),
    ]
    return users, events


def seed_database(session: Session) -> dict[str, int]:
    """Idempotently seed development users and events inside a transaction."""
    settings = get_settings()
    if settings.app_env.lower() == "production":
        raise RuntimeError("Development seed script cannot run in production environment.")

    users, events = build_seed_dataset()
    inserted_users = 0
    inserted_events = 0
    admin_id: uuid.UUID | None = None

    with transaction_scope(session):
        for user in users:
            existing_user = session.scalar(select(User).where(User.email == user.email))
            if existing_user is None:
                session.add(user)
                inserted_users += 1
                if user.role == UserRole.ADMIN:
                    admin_id = user.id
            elif existing_user.role == UserRole.ADMIN and admin_id is None:
                admin_id = existing_user.id

        for event in events:
            existing_event = session.scalar(
                select(Event).where(Event.event_code == event.event_code)
            )
            if existing_event is None:
                session.add(event)
                inserted_events += 1

        if inserted_users > 0 or inserted_events > 0:
            session.add(
                AuditLog(
                    id=uuid.uuid4(),
                    actor_user_id=admin_id,
                    action="DEV_SEED_EXECUTED",
                    entity_type="SYSTEM",
                    entity_id=None,
                    metadata_json={
                        "inserted_users": inserted_users,
                        "inserted_events": inserted_events,
                    },
                )
            )

    return {"users": inserted_users, "events": inserted_events}


def main() -> None:
    """CLI entry point for development database seeding."""
    settings = get_settings()
    configure_logging(settings.log_level)
    session = SessionLocal()
    try:
        counts = seed_database(session)
        logger.info(
            "Seed completed: %d users, %d events inserted",
            counts["users"],
            counts["events"],
        )
    finally:
        session.close()


if __name__ == "__main__":
    main()
