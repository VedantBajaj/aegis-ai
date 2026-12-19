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


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=4000)
    max_tokens: int = Field(default=256, ge=1, le=512, strict=True)


class ChatResponse(BaseModel):
    answer: str
    model: str
    latency_ms: float
    source: Literal["local_model"]


class OrderSummary(BaseModel):
    total_orders: int = Field(ge=0)
    total_revenue: float = Field(ge=0)
    currency: Literal["USD"]
    source: Literal["mock"]


def create_app(settings: Settings | None = None, adapter=None):
    settings = settings or Settings()
    model = adapter or ModelAdapter(settings)
    app = FastAPI(title="AEGIS AI API", version="0.1.0")
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.origins),
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type"],
                       expose_headers=["X-Request-ID"])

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

    @app.exception_handler(ModelError)
    async def model_error(request: Request, error: ModelError):
        return JSONResponse(status_code=error.status, content={"error": error.code, "request_id": request.state.request_id})

    @app.get("/health")
    async def health():
        return {"status": "alive"}

    @app.get("/ready")
    async def ready():
        try:
            await model.ready()
        except ModelError as exc:
            return JSONResponse(status_code=503, content={"status": "not_ready", "reason": exc.code})
        return {"status": "ready", "model": settings.model}

    @app.get("/api/orders/summary", response_model=OrderSummary)
    async def summary():
        return {"total_orders": 150, "total_revenue": 12500.50, "currency": "USD", "source": "mock"}

    @app.get("/api/models")
    async def models():
        return {"models": await model.models(), "configured": settings.model or None}

    @app.post("/api/chat", response_model=ChatResponse)
    async def chat(payload: ChatRequest):
        return await model.chat(payload.question, payload.max_tokens)

    return app
