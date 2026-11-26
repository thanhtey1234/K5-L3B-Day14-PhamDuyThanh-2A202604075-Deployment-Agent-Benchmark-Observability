"""Daily Redis-backed usage budget for mock LLM requests."""

from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from redis.exceptions import RedisError

from app.config import settings
from app.redis_client import r


PRICE_INPUT_PER_1K = 0.00015
PRICE_OUTPUT_PER_1K = 0.0006


def _usage_key() -> str:
    return f"agent:cost:{datetime.now(timezone.utc).date().isoformat()}"


def check_budget() -> None:
    """Reject calls after the current UTC day's spend reaches its configured budget."""
    try:
        current = float(r.get(_usage_key()) or 0.0)
    except (RedisError, OSError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cost guard service unavailable",
        ) from exc

    if current >= settings.daily_budget_usd:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Daily usage budget exceeded",
        )


def record_cost(input_tokens: int, output_tokens: int) -> float:
    """Accumulate estimated token cost in Redis and return this request's cost."""
    input_count = max(0, int(input_tokens))
    output_count = max(0, int(output_tokens))
    cost = (input_count * PRICE_INPUT_PER_1K + output_count * PRICE_OUTPUT_PER_1K) / 1000
    now = datetime.now(timezone.utc)
    next_day = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    ttl = max(60, int((next_day - now).total_seconds()) + 60)
    key = _usage_key()
    try:
        r.incrbyfloat(key, cost)
        r.expire(key, ttl)
    except (RedisError, OSError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cost guard service unavailable",
        ) from exc
    return cost
