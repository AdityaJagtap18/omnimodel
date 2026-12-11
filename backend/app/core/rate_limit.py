"""Fixed-window rate limiting -- Phase 2.10 hardening (docs/backend/09-implementation-roadmap.md
"rate limiting"). Reuses the Redis connection already used for the RQ queues (app.workers.queue
.get_redis()) rather than adding a new dependency or a second Redis client (Rule C).
"""

import time

from app.workers.queue import get_redis


def check_rate_limit(key: str, limit: int, window_seconds: int) -> bool:
    """Returns True if the request identified by `key` is within its limit for the current
    fixed window, incrementing the counter as a side effect. A Redis outage fails OPEN (returns
    True) -- a rate limiter must never be the reason the whole API goes down."""
    try:
        redis = get_redis()
        bucket = int(time.time()) // window_seconds
        redis_key = f"ratelimit:{key}:{bucket}"
        count = redis.incr(redis_key)
        if count == 1:
            redis.expire(redis_key, window_seconds)
        return count <= limit
    except Exception:  # noqa: BLE001 -- Redis hiccup must not block real traffic
        return True
