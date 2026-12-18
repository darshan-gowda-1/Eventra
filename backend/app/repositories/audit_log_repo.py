from typing import Protocol

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog


class AuditLogRepositoryProtocol(Protocol):
    """Persistence contract for immutable domain audit records."""

    def add(self, entry: AuditLog) -> None: ...


class SqlAlchemyAuditLogRepository:
    """SQLAlchemy-backed AuditLog repository."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, entry: AuditLog) -> None:
        self._session.add(entry)
