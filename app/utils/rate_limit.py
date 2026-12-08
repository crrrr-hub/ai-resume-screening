"""Simple in-memory rate limiter for upload endpoints."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from app.config import settings


class UploadRateLimiter:
    """Sliding-window rate limiter keyed by client IP."""

    def __init__(self, limit: int | None = None, window: int = 60) -> None:
        self.limit = limit if limit is not None else settings.upload_rate_limit_per_minute
        self.window = window
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, ip: str) -> bool:
        """Record an upload attempt and return whether it is under the limit."""
        now = time.time()
        with self._lock:
            q = self._hits[ip]
            # Drop stamps outside the window.
            while q and q[0] < now - self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True

    def remaining(self, ip: str) -> int:
        """Return how many requests remain in the current window."""
        now = time.time()
        with self._lock:
            q = self._hits[ip]
            while q and q[0] < now - self.window:
                q.popleft()
            return max(0, self.limit - len(q))


upload_rate_limiter = UploadRateLimiter()
