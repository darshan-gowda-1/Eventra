import time
from collections import defaultdict, deque
from collections.abc import Callable
from functools import lru_cache
from threading import Lock

from fastapi import Depends, Request

from app.core.config import get_settings
from app.exceptions.domain import RateLimitExceededError


class SlidingWindowRateLimiter:
    """Thread-safe in-process sliding window rate limiter keyed by client IP."""

    def __init__(
        self,
        max_requests: int,
        window_seconds: int,
        time_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._time_fn = time_fn
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str) -> bool:
        """Record an attempt for key and return True if within rate limit."""
        now = self._time_fn()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                return False
            bucket.append(now)
            return True


@lru_cache
def get_auth_rate_limiter() -> SlidingWindowRateLimiter:
    """Provide singleton SlidingWindowRateLimiter configured from Settings."""
    settings = get_settings()
    return SlidingWindowRateLimiter(
        max_requests=settings.auth_rate_limit_requests,
        window_seconds=settings.auth_rate_limit_window_seconds,
    )


def enforce_auth_rate_limit(
    request: Request,
    limiter: SlidingWindowRateLimiter = Depends(get_auth_rate_limiter),
) -> None:
    """FastAPI dependency enforcing rate limits on authentication endpoints."""
    forwarded = request.headers.get("X-Forwarded-For")
    client_ip = (
        forwarded.split(",")[0].strip()
        if forwarded
        else (request.client.host if request.client else "unknown")
    )
    if not limiter.allow(client_ip):
        raise RateLimitExceededError(retry_after_seconds=limiter.window_seconds)
