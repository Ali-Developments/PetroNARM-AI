import logging
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Ensure backend root is on sys.path for robust standalone & container execution
AGENT_ROOT = Path(__file__).resolve().parent.parent
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))


def resolve_coding_env() -> Path:
    """Locate .env relative to backend root without hardcoded OS-specific paths."""
    local_env = AGENT_ROOT / ".env"
    if local_env.is_file():
        return local_env
    current = Path(__file__).resolve().parent
    for _ in range(6):
        candidate = current / "Coding" / ".env"
        if candidate.is_file():
            return candidate
        current = current.parent
    return local_env


coding_env_path = resolve_coding_env()
if coding_env_path.exists():
    load_dotenv(dotenv_path=coding_env_path, override=False)

# Mirror LangSmith / LangChain environment variables for unified SDK compatibility
langsmith_key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
if langsmith_key:
    os.environ.setdefault("LANGSMITH_API_KEY", langsmith_key)
    os.environ.setdefault("LANGCHAIN_API_KEY", langsmith_key)

tracing_val = os.getenv("LANGSMITH_TRACING") or os.getenv("LANGCHAIN_TRACING_V2")
if tracing_val:
    os.environ.setdefault("LANGSMITH_TRACING", tracing_val)
    os.environ.setdefault("LANGCHAIN_TRACING_V2", tracing_val)

endpoint_val = os.getenv("LANGSMITH_ENDPOINT") or os.getenv("LANGCHAIN_ENDPOINT")
if endpoint_val:
    os.environ.setdefault("LANGSMITH_ENDPOINT", endpoint_val)
    os.environ.setdefault("LANGCHAIN_ENDPOINT", endpoint_val)

project_val = os.getenv("LANGSMITH_PROJECT") or os.getenv("LANGCHAIN_PROJECT") or "PW-ADAPT-Agent-Demo"
os.environ["LANGSMITH_PROJECT"] = project_val
os.environ["LANGCHAIN_PROJECT"] = project_val

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.v1 import api_v1_router
from app.core.security import AbuseProtectionMiddleware, AdminAuthMiddleware

app = FastAPI(
    title="PetroNARM AI API",
    description="Produced Water Adaptation & Treatment Decision Support System (FastAPI + LangGraph)",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# Configurable CORS setup for local web dashboard and production cloud clients
DEFAULT_CORS_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:5000",
    "http://127.0.0.1:5000",
    "http://localhost:5500",
    "http://127.0.0.1:5500",
    "https://petronarm-ai.pages.dev",
]

cors_env = os.getenv("CORS_ORIGINS", "")
configured_origins = [o.strip() for o in cors_env.split(",") if o.strip() and o.strip() != "*"]
allowed_origins = list(dict.fromkeys(DEFAULT_CORS_ORIGINS + configured_origins))
cors_origin_regex = os.getenv("CORS_ORIGIN_REGEX", r"^https://.*\.pages\.dev$").strip() or None

# IMPORTANT: Starlette wraps middleware in LIFO order.
# Register inner security middleware FIRST and CORSMiddleware LAST so CORS
# is the OUTERMOST layer and attaches Access-Control-Allow-Origin to ALL
# responses (including 401, 413, 429, and 503).
app.add_middleware(AbuseProtectionMiddleware)
app.add_middleware(AdminAuthMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=cors_origin_regex,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "X-Admin-Token",
        "X-Access-Token",
        "X-User-ID",
        "X-Session-ID",
        "X-Provider-API-Key",
        "X-Key-Mode",
        "Accept",
        "Origin",
        "X-Requested-With",
    ],
)

# Include versioned API router
app.include_router(api_v1_router)


@app.get("/")
def root():
    return {
        "project": "PetroNARM AI",
        "description": "Produced Water Adaptation & Treatment Decision Support System",
        "documentation": "/docs",
        "health": "/api/v1/health",
        "readiness": "/api/v1/ready",
        "version": "1.0.0",
    }


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "8000"))
    reload_flag = os.getenv("DEPLOYMENT_ENV", "development").strip().lower() != "production"
    uvicorn.run("app.main:app", host="0.0.0.0", port=port, reload=reload_flag)
