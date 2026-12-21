import json
import logging
import time
from uuid import uuid4
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .config import Settings
from .model import ModelAdapter, ModelError

logger = logging.getLogger("aegis.requests")
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
logger.setLevel(logging.INFO)


# Validate incoming JSON even when a caller skips the dashboard. A strict
# integer prevents true/false from being interpreted as a token count.
class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=4000)
    max_tokens: int = Field(default=256, ge=1, le=512, strict=True)


# Only these fields reach the browser. The adapter discards provider internals.
class ChatResponse(BaseModel):
    answer: str
    model: str
    latency_ms: float
    source: Literal["local_model"]
    retried: bool = False


# Label the sample explicitly so the dashboard cannot mistake it for live sales.
class OrderSummary(BaseModel):
    total_orders: int = Field(ge=0)
    total_revenue: float = Field(ge=0)
    currency: Literal["USD"]
    source: Literal["mock"]


# Construct one FastAPI app with a shared adapter. Injecting settings lets
# tests use temporary servers without changing the developer's private .env.
def create_app(settings: Settings | None = None, adapter=None):
    settings = settings or Settings()
    model = adapter or ModelAdapter(settings)
    app = FastAPI(title="AEGIS AI API", version="0.1.0")
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.origins),
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type"],
                       expose_headers=["X-Request-ID"])

    # Give each request an ID for matching a browser failure to its log entry.
    # Log the route and elapsed time without question text, answers or tokens.
    @app.middleware("http")
    async def request_log(request: Request, call_next):
        request_id = uuid4().hex
        request.state.request_id = request_id
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        logger.info(json.dumps({"event": "request", "request_id": request_id,
            "method": request.method, "path": request.scope.get("route").path if request.scope.get("route") else "unmatched",
            "status": response.status_code, "latency_ms": round((time.perf_counter()-start)*1000, 2)}))
        return response

    # Return only known error codes. Preserve the existing error format on
    # first-attempt failures and tell the user when a retry also failed.
    @app.exception_handler(ModelError)
    async def model_error(request: Request, error: ModelError):
        body = {"error": error.code, "request_id": request.state.request_id}
        if error.retried:
            body["retried"] = True
        return JSONResponse(status_code=error.status, content=body)

    # Docker checks the API itself here. Orders should work if LM Studio stops.
    @app.get("/health")
    async def health():
        return {"status": "alive"}

    # The Check model button needs a quick catalog lookup, without paying
    # the cost of generating an answer. A failed dependency returns HTTP 503.
    @app.get("/ready")
    async def ready():
        try:
            await model.ready()
        except ModelError as exc:
            return JSONResponse(status_code=503, content={"status": "not_ready", "reason": exc.code})
        return {"status": "ready", "model": settings.model}

    # Return a repeatable example for dashboard and recovery tests. The UI
    # calculates average order value from these two numbers.
    @app.get("/api/orders/summary", response_model=OrderSummary)
    async def summary():
        return {"total_orders": 150, "total_revenue": 12500.50, "currency": "USD", "source": "mock"}

    # Show the configured ID alongside the catalog to diagnose naming mistakes.
    @app.get("/api/models")
    async def models():
        return {"models": await model.models(), "configured": settings.model or None}

    # Hand one validated question to the adapter. Keeping retry decisions
    # in that one place prevents the API and browser from duplicating calls.
    @app.post("/api/chat", response_model=ChatResponse)
    async def chat(payload: ChatRequest):
        return await model.chat(payload.question, payload.max_tokens)

    return app
