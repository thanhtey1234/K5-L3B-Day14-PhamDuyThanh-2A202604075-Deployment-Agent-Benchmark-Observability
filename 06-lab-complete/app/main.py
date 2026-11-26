"""Production-ready Day 14 agent API."""

import json
import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel, Field
from fastapi.responses import JSONResponse

from app.auth import verify_api_key
from app.config import settings
from app.cost_guard import check_budget, record_cost
from app.rate_limiter import check_rate_limit
from app.redis_client import r, redis_healthy
from utils.mock_llm import ask as llm_ask


class JsonFormatter(logging.Formatter):
    """Render each application log record as exactly one JSON object."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "lvl": record.levelname,
        }
        if isinstance(record.msg, dict):
            payload.update(record.msg)
        else:
            payload["message"] = record.getMessage()
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
root_logger = logging.getLogger()
root_logger.handlers.clear()
root_logger.addHandler(handler)
root_logger.setLevel(logging.INFO)
logger = logging.getLogger("agent")


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Let Uvicorn drain in-flight requests, then close the Redis pool."""
    try:
        yield
    finally:
        r.close()


app = FastAPI(title="Production AI Agent", lifespan=lifespan)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    user_id: str | None = None


@app.middleware("http")
async def log_requests(request: Request, call_next):
    started = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    finally:
        logger.info({
            "event": "request",
            "method": request.method,
            "path": request.url.path,
            "status": status_code,
            "ms": round((time.perf_counter() - started) * 1000, 2),
            "environment": settings.environment,
        })


@app.get("/health")
def health():
    """Liveness: report that the process is running, independent of Redis."""
    return {"status": "ok"}


@app.get("/ready")
def ready():
    """Readiness: only route traffic when Redis is reachable."""
    if not redis_healthy():
        return JSONResponse(
            status_code=503,
            content={"ready": False, "status": "unavailable", "detail": "Redis is unavailable"},
        )
    return {"ready": True, "status": "ready"}


@app.post("/ask")
def ask(body: AskRequest, api_key: str = Depends(verify_api_key)):
    check_rate_limit(api_key)
    check_budget()
    answer = llm_ask(body.question)
    # The supplied mock has no tokenizer; whitespace tokens provide a stable estimate.
    input_tokens = max(1, len(body.question.split()))
    output_tokens = max(1, len(answer.split()))
    request_cost = record_cost(input_tokens, output_tokens)
    return {
        "question": body.question,
        "answer": answer,
        "usage": {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": request_cost,
        },
    }
