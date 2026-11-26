"""Redis-backed per-API-key sliding-window rate limiter."""

import hashlib
import math
import time
import uuid

from fastapi import HTTPException, status
from redis.exceptions import RedisError

from app.config import settings
from app.redis_client import r


WINDOW_MS = 60_000
_SLIDING_WINDOW = """
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
local count = redis.call('ZCARD', KEYS[1])
if count >= limit then
    local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
    local retry_ms = math.max(1, tonumber(oldest[2]) + window - now)
    return {0, retry_ms}
end
redis.call('ZADD', KEYS[1], now, ARGV[4])
redis.call('EXPIRE', KEYS[1], 120)
return {1, 0}
"""


def check_rate_limit(key: str) -> None:
    """Allow at most RATE_LIMIT_PER_MINUTE calls in the previous 60 seconds."""
    key_digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    redis_key = f"agent:rate:{key_digest}"
    now_ms = int(time.time() * 1000)
    try:
        allowed, retry_ms = r.eval(
            _SLIDING_WINDOW,
            1,
            redis_key,
            now_ms,
            WINDOW_MS,
            settings.rate_limit_per_minute,
            f"{now_ms}:{uuid.uuid4().hex}",
        )
    except RedisError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Rate limiting service unavailable",
        ) from exc

    if int(allowed) != 1:
        retry_after = max(1, math.ceil(int(retry_ms) / 1000))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(retry_after)},
        )
