"""
Production security, public abuse-prevention, and admin protection middleware
for PetroNARM AI FastAPI backend.

Public Access Model:
- Normal users can access the dashboard, samples, engineering tools, and
  PetroNARM Agent chat WITHOUT entering a manual application access token.
- Administrative & sensitive endpoints (registry mode switch, hardware actuation,
  admin controls) require PETRONARM_ADMIN_TOKEN (or legacy PETRONARM_ACCESS_TOKEN).

Abuse Prevention & Cost Protection:
- Emergency inference shutdown switch (INFERENCE_SHUTDOWN=true -> HTTP 503).
- Per-IP and per-session sliding-window rate limits (RATE_LIMIT_RPM / LLM_RATE_LIMIT_RPM).
- Daily per-IP anonymous quota (DAILY_IP_QUOTA) + Global daily inference quota
  (GLOBAL_DAILY_LLM_QUOTA) — resetting browser sessions cannot bypass IP/global limits.
- Maximum concurrent inference requests semaphore (MAX_CONCURRENT_INFERENCE).
- Maximum request payload size guard (MAX_REQUEST_BYTES).
"""

import asyncio
import datetime
import hmac
import json
import os
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Deque, Dict

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

PUBLIC_HEALTH_PATHS = {
    "/",
    "/docs",
    "/redoc",
    "/openapi.json",
    "/api/v1/health",
    "/api/v1/ready",
}

# Sensitive / administrative routes that ALWAYS require admin auth when configured
ADMIN_PROTECTED_PREFIXES = (
    "/api/v1/agent/registry/mode",
    "/api/v1/hardware",
    "/api/v1/admin",
)


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class AdminAuthMiddleware(BaseHTTPMiddleware):
    """
    Protects administrative and sensitive hardware/registry endpoints with
    PETRONARM_ADMIN_TOKEN (falling back to PETRONARM_ACCESS_TOKEN if set).
    Public dashboard and chat endpoints remain accessible without a manual token.
    """

    async def dispatch(self, request: Request, call_next):
        if request.method == "OPTIONS":
            return await call_next(request)

        path = request.url.path.rstrip("/")
        is_admin_route = any(path == p or path.startswith(p + "/") for p in ADMIN_PROTECTED_PREFIXES)
        if not is_admin_route:
            return await call_next(request)

        expected = (
            os.getenv("PETRONARM_ADMIN_TOKEN", "").strip()
            or os.getenv("PETRONARM_ACCESS_TOKEN", "").strip()
        )
        if not expected:
            return await call_next(request)

        provided = (
            request.headers.get("x-admin-token", "").strip()
            or request.headers.get("x-access-token", "").strip()
        )
        if not provided:
            auth = request.headers.get("authorization", "").strip()
            if auth.lower().startswith("bearer "):
                provided = auth[7:].strip()

        if not provided or not hmac.compare_digest(provided, expected):
            return JSONResponse(
                status_code=401,
                content={
                    "detail": "Unauthorized: valid administrator token required for sensitive or administrative operations."
                },
            )

        return await call_next(request)


class AbuseProtectionMiddleware(BaseHTTPMiddleware):
    """
    Enforces payload size limits, emergency inference shutdown, per-IP and
    per-session rate limits, daily IP/global inference quotas, and concurrent
    inference caps to protect free-tier compute credits.
    """

    def __init__(self, app):
        super().__init__(app)
        self._general_ip_hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._llm_ip_hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._llm_session_hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._daily_date: str = ""
        self._daily_ip_counts: Dict[str, int] = defaultdict(int)
        self._daily_global_count: int = 0
        self._semaphore_limit: int = 0
        self._inference_semaphore: asyncio.Semaphore | None = None
        self._usage_file = Path(os.getenv("PETRONARM_USAGE_FILE", "/data/usage_stats.json"))
        self._load_daily_usage()

    def _today(self) -> str:
        return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")

    def _load_daily_usage(self) -> None:
        today = self._today()
        self._daily_date = today
        try:
            if self._usage_file.is_file():
                raw = json.loads(self._usage_file.read_text(encoding="utf-8"))
                if raw.get("date") == today:
                    self._daily_global_count = int(raw.get("global_count", 0))
                    for ip, cnt in (raw.get("ip_counts") or {}).items():
                        self._daily_ip_counts[ip] = int(cnt)
        except Exception:
            pass

    def _save_daily_usage(self) -> None:
        try:
            self._usage_file.parent.mkdir(parents=True, exist_ok=True)
            self._usage_file.write_text(
                json.dumps(
                    {
                        "date": self._daily_date,
                        "global_count": self._daily_global_count,
                        "ip_counts": dict(self._daily_ip_counts),
                    }
                ),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _reset_day_if_needed(self) -> None:
        today = self._today()
        if self._daily_date != today:
            self._daily_date = today
            self._daily_ip_counts.clear()
            self._daily_global_count = 0

    def _get_semaphore(self) -> asyncio.Semaphore:
        limit = max(1, int(os.getenv("MAX_CONCURRENT_INFERENCE", "4")))
        if self._inference_semaphore is None or self._semaphore_limit != limit:
            self._semaphore_limit = limit
            self._inference_semaphore = asyncio.Semaphore(limit)
        return self._inference_semaphore

    async def dispatch(self, request: Request, call_next):
        if request.method == "OPTIONS" or request.url.path in PUBLIC_HEALTH_PATHS:
            return await call_next(request)

        # 1. Payload size guard (always active)
        max_bytes = int(os.getenv("MAX_REQUEST_BYTES", "1048576"))
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > max_bytes:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": f"Request payload exceeds maximum allowed size ({max_bytes} bytes)."},
                    )
            except ValueError:
                pass

        is_llm_endpoint = request.url.path.rstrip("/") == "/api/v1/agent/chat"

        # 2. Emergency inference shutdown switch
        if is_llm_endpoint and os.getenv("INFERENCE_SHUTDOWN", "false").strip().lower() == "true":
            return JSONResponse(
                status_code=503,
                content={
                    "detail": "AI inference is temporarily paused by the administrator (emergency quota protection)."
                },
            )

        # 3. Rate limits & daily quotas (active by default in production or when RATE_LIMIT_ENABLED=true)
        if os.getenv("RATE_LIMIT_DISABLED", "false").lower() == "true":
            return await call_next(request)
        deployment_env = os.getenv("DEPLOYMENT_ENV", "development").strip().lower()
        explicitly_enabled = os.getenv("RATE_LIMIT_ENABLED", "false").strip().lower() == "true"
        if deployment_env != "production" and not explicitly_enabled:
            return await call_next(request)

        now = time.monotonic()
        window_sec = 60.0
        ip = _extract_client_ip(request)
        session_id = request.headers.get("x-session-id", "").strip()[:64]

        if is_llm_endpoint:
            # Per-IP RPM
            llm_rpm = int(os.getenv("LLM_RATE_LIMIT_RPM", "12"))
            ip_bucket = self._llm_ip_hits[ip]
            while ip_bucket and (now - ip_bucket[0]) > window_sec:
                ip_bucket.popleft()
            if len(ip_bucket) >= llm_rpm:
                retry_after = max(1, int(window_sec - (now - ip_bucket[0])))
                return JSONResponse(
                    status_code=429,
                    headers={"Retry-After": str(retry_after)},
                    content={"detail": f"Inference rate limit exceeded ({llm_rpm} requests/min). Retry after {retry_after}s."},
                )

            # Per-session RPM (if session header provided)
            if session_id:
                sess_bucket = self._llm_session_hits[session_id]
                while sess_bucket and (now - sess_bucket[0]) > window_sec:
                    sess_bucket.popleft()
                if len(sess_bucket) >= llm_rpm:
                    retry_after = max(1, int(window_sec - (now - sess_bucket[0])))
                    return JSONResponse(
                        status_code=429,
                        headers={"Retry-After": str(retry_after)},
                        content={"detail": f"Session rate limit exceeded ({llm_rpm} requests/min). Retry after {retry_after}s."},
                    )

            # Daily per-IP and Global quotas (cannot be bypassed by resetting session)
            self._reset_day_if_needed()
            daily_ip_quota = int(os.getenv("DAILY_IP_QUOTA", "100"))
            global_daily_quota = int(os.getenv("GLOBAL_DAILY_LLM_QUOTA", "500"))
            if self._daily_global_count >= global_daily_quota:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Global daily AI inference quota reached. Please try again tomorrow (UTC)."},
                )
            if self._daily_ip_counts[ip] >= daily_ip_quota:
                return JSONResponse(
                    status_code=429,
                    content={"detail": f"Daily usage limit reached ({daily_ip_quota} requests/day per IP). Please try again tomorrow (UTC)."},
                )

            ip_bucket.append(now)
            if session_id:
                self._llm_session_hits[session_id].append(now)
            self._daily_ip_counts[ip] += 1
            self._daily_global_count += 1
            self._save_daily_usage()

            # Concurrency limiter on inference
            sem = self._get_semaphore()
            if sem.locked() and sem._value == 0:
                return JSONResponse(
                    status_code=429,
                    headers={"Retry-After": "5"},
                    content={"detail": "Server inference capacity is currently busy. Please retry in a few seconds."},
                )
            async with sem:
                return await call_next(request)

        # General API per-IP RPM
        general_rpm = int(os.getenv("RATE_LIMIT_RPM", "60"))
        gen_bucket = self._general_ip_hits[ip]
        while gen_bucket and (now - gen_bucket[0]) > window_sec:
            gen_bucket.popleft()
        if len(gen_bucket) >= general_rpm:
            retry_after = max(1, int(window_sec - (now - gen_bucket[0])))
            return JSONResponse(
                status_code=429,
                headers={"Retry-After": str(retry_after)},
                content={"detail": f"Rate limit exceeded ({general_rpm} requests/min). Please retry after {retry_after}s."},
            )
        gen_bucket.append(now)
        return await call_next(request)
