from enum import StrEnum


class UserRole(StrEnum):
    """Supported RBAC user roles."""

    CUSTOMER = "CUSTOMER"
    ADMIN = "ADMIN"


class BookingStatus(StrEnum):
    """Lifecycle states for a ticket booking."""

    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"
