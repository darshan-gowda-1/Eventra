from __future__ import annotations

import os
import sys
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import configure_logging, get_logger
from app.core.security import hash_password
from app.database import SessionLocal, transaction_scope
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.auth import RegisterRequest
from app.utils.clock import utc_now

logger = get_logger(__name__)


def bootstrap_admin_user(
    session: Session,
    email: str,
    password: str,
    full_name: str = "EVENTRA Platform Admin",
) -> bool:
    """Idempotently create an ADMIN account from explicit credentials.

    Returns True if a new admin user was created, or False if the account already exists.
    Never logs plaintext credentials or falls back to hardcoded passwords.
    """
    validated = RegisterRequest(full_name=full_name, email=email, password=password)
    normalized_email = validated.email
    existing = session.scalar(select(User).where(User.email == normalized_email))
    if existing is not None:
        logger.info("Admin bootstrap skipped: account already exists user_id=%s", existing.id)
        return False

    now = utc_now()
    admin = User(
        id=uuid.uuid4(),
        full_name=validated.full_name,
        email=normalized_email,
        password_hash=hash_password(validated.password),
        role=UserRole.ADMIN,
        created_at=now,
        updated_at=now,
    )
    session.add(admin)
    session.flush()
    logger.info("Bootstrapped production admin user_id=%s", admin.id)
    return True


def main() -> None:
    """CLI entrypoint reading BOOTSTRAP_ADMIN_* environment variables."""
    configure_logging("INFO")
    email = os.environ.get("BOOTSTRAP_ADMIN_EMAIL", "").strip()
    password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", "")
    full_name = os.environ.get("BOOTSTRAP_ADMIN_FULL_NAME", "EVENTRA Platform Admin").strip()

    if not email or not password:
        logger.error(
            "BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD must be set to bootstrap an admin."
        )
        sys.exit(1)

    with SessionLocal() as session, transaction_scope(session):
        bootstrap_admin_user(
            session=session,
            email=email,
            password=password,
            full_name=full_name or "EVENTRA Platform Admin",
        )


if __name__ == "__main__":
    main()
