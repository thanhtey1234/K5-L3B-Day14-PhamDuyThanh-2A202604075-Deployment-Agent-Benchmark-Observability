"""Lazy Redis client shared by readiness, rate limiting, and cost guard."""

import redis
from redis.exceptions import RedisError

from app.config import settings


# Creating a client does not open a connection. The app can start while Redis is down.
r = redis.Redis.from_url(
    settings.redis_url,
    decode_responses=True,
    socket_connect_timeout=2,
    socket_timeout=2,
    health_check_interval=30,
)


def redis_healthy() -> bool:
    try:
        return bool(r.ping())
    except (RedisError, OSError, ValueError):
        return False
