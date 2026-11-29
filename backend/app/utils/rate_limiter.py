import threading
import time
from collections import defaultdict, deque
from typing import Optional

from fastapi import HTTPException, Request, status

from backend.app.config import settings

try:
    import redis
except ImportError:  # pragma: no cover
    redis = None


class RateLimiter:
    """Redis-backed sliding window rate limiter with thread-safe in-memory fallback."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._memory_buckets: dict[str, deque[float]] = defaultdict(deque)
        self._redis_client: Optional["redis.Redis"] = None
        if settings.REDIS_URL.strip() and redis is not None:
            try:
                client = redis.from_url(settings.REDIS_URL.strip(), decode_responses=True)
                client.ping()
                self._redis_client = client
            except Exception:
                self._redis_client = None

    def check(self, key: str, limit: int, window_seconds: int) -> None:
        now = time.time()
        if self._redis_client is not None:
            try:
                pipe = self._redis_client.pipeline()
                redis_key = f"rl:{key}"
                pipe.zremrangebyscore(redis_key, 0, now - window_seconds)
                pipe.zcard(redis_key)
                pipe.zadd(redis_key, {f"{now}:{threading.get_ident()}": now})
                pipe.expire(redis_key, window_seconds + 5)
                _, current_count, _, _ = pipe.execute()
                if int(current_count) >= limit:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail="Too many requests. Please wait a moment and try again.",
                    )
                return
            except HTTPException:
                raise
            except Exception:
                pass

        with self._lock:
            bucket = self._memory_buckets[key]
            cutoff = now - window_seconds
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please wait a moment and try again.",
                )
            bucket.append(now)


rate_limiter = RateLimiter()


def enforce_rate_limit(request: Request, scope: str, limit: int = 10, window_seconds: int = 60, identifier: str = "") -> None:
    client_ip = request.client.host if request.client else "unknown"
    key = f"{scope}:{client_ip}:{identifier.lower().strip()}"
    rate_limiter.check(key, limit=limit, window_seconds=window_seconds)
