"""Simple sliding-window rate limiting (per process).

Good enough for a single-instance personal deployment. For several instances behind a load
balancer, back this with a shared store such as Redis (see docs/SECURITY_AND_PRIVACY.md).
"""

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import Request

from app.core.config import get_settings
from app.core.errors import AppError


class RateLimitedError(AppError):
    status_code = 429
    code = "rate_limited"


class SlidingWindow:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window: float) -> float | None:
        """Records a hit. Returns seconds to wait when over the limit, else None."""
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= now - window:
                q.popleft()
            if len(q) >= limit:
                return window - (now - q[0])
            q.append(now)
            if len(self._hits) > 50_000:  # bound memory
                for k in [k for k, v in self._hits.items() if not v][:10_000]:
                    del self._hits[k]
            return None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = SlidingWindow()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def rate_limit(bucket: str, limit: int, window: float = 60.0, by: str = "ip") -> Callable[[Request], None]:
    """FastAPI dependency: `Depends(rate_limit("auth", 10, 60))`. `by` is "ip" or "user"."""

    def dep(request: Request) -> None:
        if not get_settings().rate_limit_enabled:
            return
        key = client_ip(request)
        if by == "user":
            auth = request.headers.get("authorization", "")
            key = auth[-24:] or key  # token suffix identifies the session without storing it
        wait = limiter.hit(f"{bucket}:{key}", limit, window)
        if wait is not None:
            raise RateLimitedError(f"Too many requests. Try again in {int(wait) + 1} seconds.")

    return dep
