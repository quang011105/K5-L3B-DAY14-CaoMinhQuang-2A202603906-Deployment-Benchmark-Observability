"""
Cost guard (tiêu chí 8) — cộng dồn chi phí LLM vào Redis.
"""
import logging
import time

import redis
from fastapi import HTTPException

from app.config import settings
from app.redis_client import r

logger = logging.getLogger(__name__)

# Giá USD / 1K tokens (tham khảo gpt-4o-mini)
PRICE_INPUT_PER_1K = 0.00015
PRICE_OUTPUT_PER_1K = 0.0006


def _daily_cost_key() -> str:
    today = time.strftime("%Y-%m-%d", time.gmtime())
    return f"cost:daily:{today}"


def check_budget() -> None:
    """Gọi TRƯỚC khi gọi LLM. Hết budget → raise HTTPException(status_code=402)."""
    if r is None:
        return

    try:
        raw = r.get(_daily_cost_key())
        current_cost = float(raw) if raw is not None else 0.0
    except redis.RedisError as exc:
        logger.warning("redis_cost_check_error: %s", exc)
        return

    if current_cost >= settings.daily_budget_usd:
        raise HTTPException(
            status_code=402,
            detail="Daily budget exceeded",
        )


def record_cost(input_tokens: int, output_tokens: int) -> float:
    """Gọi SAU khi gọi LLM. Cộng chi phí của request vào tổng, trả về chi phí request."""
    cost = (
        (input_tokens / 1000.0) * PRICE_INPUT_PER_1K
        + (output_tokens / 1000.0) * PRICE_OUTPUT_PER_1K
    )
    if r is None:
        return cost

    key = _daily_cost_key()
    try:
        pipe = r.pipeline()
        pipe.incrbyfloat(key, cost)
        pipe.expire(key, 86400 * 2)
        pipe.execute()
    except redis.RedisError as exc:
        logger.warning("redis_cost_record_error: %s", exc)

    return cost
