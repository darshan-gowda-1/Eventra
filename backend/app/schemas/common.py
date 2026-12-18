import math

from pydantic import BaseModel, model_validator


class PaginatedResponse[T](BaseModel):
    """Standard paginated list wrapper."""

    items: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int = 0

    @model_validator(mode="after")
    def _compute_total_pages(self) -> "PaginatedResponse[T]":
        """Calculate total available pages."""
        self.total_pages = 0 if self.total == 0 else math.ceil(self.total / self.page_size)
        return self
