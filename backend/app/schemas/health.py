from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Liveness probe response schema."""

    status: Literal["ok"]
    service: str
    environment: str
    timestamp: datetime


class ReadinessResponse(BaseModel):
    """Database readiness probe response schema."""

    status: Literal["ready", "unavailable"]
    database: Literal["connected", "disconnected"]
    timestamp: datetime
