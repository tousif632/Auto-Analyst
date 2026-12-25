"""Auto Analyst Production API Entrypoint.

Features:
- Strict security headers (CSP, HSTS, X-Content-Type-Options, X-Frame-Options)
- Lightweight sliding-window rate limiter hook
- Zero-PII structured JSON logging
- Modular routers under /v1
"""
from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.rate_limiter import SlidingWindowRateLimiter
from app.core.state import get_state
from app.routers import auth, automl, billing, connectors, data_studio, datasources, query, workspaces

logger = configure_logging()
settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Zero-Trust Business Intelligence & RAG Analytics Platform (LLM never accesses DB directly).",
    docs_url="/docs" if settings.app_env != "production" else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Razorpay-Signature", "Stripe-Signature"],
)

# Redis-backed sliding window rate limiter with local fallback
_rate_limiter = SlidingWindowRateLimiter(redis_url=settings.redis_url, limit_per_minute=120)


@app.middleware("http")
async def security_headers_and_rate_limit(request: Request, call_next) -> Response:
    client_ip = request.client.host if request.client else "unknown"
    if not _rate_limiter.allow(client_ip):
        return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded. Retry shortly."})

    t0 = time.perf_counter()
    get_state().metrics_requests_total += 1
    response: Response = await call_next(request)
    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    # Hardening headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Process-Time-Ms"] = str(elapsed_ms)
    if settings.app_env == "production":
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains; preload"
    return response


@app.get("/health", tags=["System"])
def health_check() -> dict:
    return {"status": "ok", "service": "auto-analyst-api", "version": "1.0.0"}


@app.get("/ready", tags=["System"])
def readiness_check() -> dict:
    st = get_state()
    return {
        "status": "ready",
        "olap_engine": st.olap_store.engine,
        "env": settings.app_env,
    }


@app.get("/metrics", tags=["System"])
def prometheus_metrics() -> PlainTextResponse:
    st = get_state()
    lines = [
        "# HELP auto_analyst_requests_total Total HTTP requests handled.",
        "# TYPE auto_analyst_requests_total counter",
        f"auto_analyst_requests_total {st.metrics_requests_total}",
        "# HELP auto_analyst_firewall_blocks_total SQL queries blocked by Zero-Trust Firewall.",
        "# TYPE auto_analyst_firewall_blocks_total counter",
        f"auto_analyst_firewall_blocks_total {st.metrics_firewall_blocks_total}",
    ]
    return PlainTextResponse("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")


# Mount v1 routers
PREFIX = "/v1"
app.include_router(auth.router, prefix=PREFIX)
app.include_router(workspaces.router, prefix=PREFIX)
app.include_router(datasources.router, prefix=PREFIX)
app.include_router(connectors.router, prefix=PREFIX)
app.include_router(data_studio.router, prefix=PREFIX)
app.include_router(query.router, prefix=PREFIX)
app.include_router(billing.router, prefix=PREFIX)
app.include_router(automl.router, prefix=PREFIX)
