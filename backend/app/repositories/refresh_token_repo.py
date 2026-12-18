from datetime import datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.refresh_token_session import RefreshTokenSession


class RefreshTokenRepositoryProtocol(Protocol):
    """Persistence contract for hashed refresh token sessions."""

    def add(self, session_record: RefreshTokenSession) -> None: ...

    def get_by_token_hash(self, token_hash: str) -> RefreshTokenSession | None: ...

    def revoke(self, session_record: RefreshTokenSession, revoked_at: datetime) -> None: ...

    def revoke_all_for_user(self, user_id: UUID, revoked_at: datetime) -> None: ...


class SqlAlchemyRefreshTokenRepository:
    """SQLAlchemy-backed RefreshTokenSession repository."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, session_record: RefreshTokenSession) -> None:
        self._session.add(session_record)

    def get_by_token_hash(self, token_hash: str) -> RefreshTokenSession | None:
        return self._session.scalar(
            select(RefreshTokenSession).where(RefreshTokenSession.token_hash == token_hash)
        )

    def revoke(self, session_record: RefreshTokenSession, revoked_at: datetime) -> None:
        session_record.revoked_at = revoked_at

    def revoke_all_for_user(self, user_id: UUID, revoked_at: datetime) -> None:
        self._session.execute(
            update(RefreshTokenSession)
            .where(
                RefreshTokenSession.user_id == user_id,
                RefreshTokenSession.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )
