"""Redis-backed Sliding Window Rate Limiter with safe in-process fallback."""
from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional


class SlidingWindowRateLimiter:
    def __init__(self, redis_url: str = "", limit_per_minute: int = 120) -> None:
        self.limit = limit_per_minute
        self._redis = None
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)
        if redis_url:
            try:
                import redis  # type: ignore

                self._redis = redis.Redis.from_url(redis_url, decode_responses=True, socket_timeout=1.0)
            except Exception:
                self._redis = None

    def allow(self, key: str) -> bool:
        now = time.time()
        window_start = now - 60.0
        if self._redis is not None:
            try:
                rk = f"aa:rl:{key}"
                pipe = self._redis.pipeline()
                pipe.zremrangebyscore(rk, 0, window_start)
                pipe.zadd(rk, {f"{now}": now})
                pipe.zcard(rk)
                pipe.expire(rk, 70)
                _, _, count, _ = pipe.execute()
                return int(count) <= self.limit
            except Exception:
                # Fail gracefully to local memory if Redis briefly unavailable
                pass

        bucket = self._buckets[key]
        while bucket and bucket[0] < window_start:
            bucket.popleft()
        if len(bucket) >= self.limit:
            return False
        bucket.append(now)
        return True
