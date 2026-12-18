from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Enum, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.database import Base
from app.models.enums import UserRole
from app.utils.clock import utc_now

if TYPE_CHECKING:
    from app.models.audit_log import AuditLog
    from app.models.booking import Booking
    from app.models.refresh_token_session import RefreshTokenSession


class User(Base):
    """Registered customer or administrator account."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "email = LOWER(TRIM(email)) AND LENGTH(TRIM(email)) > 0",
            name="email_normalized",
        ),
        CheckConstraint("LENGTH(TRIM(full_name)) > 0", name="full_name_nonempty"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role"),
        nullable=False,
        default=UserRole.CUSTOMER,
        server_default=UserRole.CUSTOMER.value,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )

    bookings: Mapped[list[Booking]] = relationship(
        "Booking",
        back_populates="user",
        passive_deletes=True,
    )
    refresh_sessions: Mapped[list[RefreshTokenSession]] = relationship(
        "RefreshTokenSession",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    audit_logs: Mapped[list[AuditLog]] = relationship(
        "AuditLog",
        back_populates="actor_user",
    )

    @validates("email")
    def _normalize_email(self, _key: str, value: str) -> str:
        return value.strip().lower()

    @validates("full_name")
    def _normalize_full_name(self, _key: str, value: str) -> str:
        return value.strip()
