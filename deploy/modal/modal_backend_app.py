"""
PetroNARM AI — Modal Serverless CPU Backend (FastAPI + LangGraph)
Hosts the complete Python FastAPI + LangGraph + ReportLab + engineering backend
at a public HTTPS URL using Modal's free Starter compute credits ($30/mo).

- CPU-only slim container (~140 MB RSS, 0.5 vCPU, 512 MB RAM, scale-to-zero).
- Persistent Modal Volume `petronarm-backend-data` mounted at `/data` for PDF reports.
- Secrets loaded from Modal Secret `petronarm-backend-secrets` (GROQ_API_KEY,
  OPENROUTER_API_KEY, LANGSMITH_API_KEY, MODAL_AUTH_TOKEN, PETRONARM_ACCESS_TOKEN,
  KARNAK_INFERENCE_URL, PETRONARM_INFERENCE_URL).
"""

import os
import sys
from pathlib import Path

import modal

APP_NAME = "petronarm-backend"
DATA_VOL_NAME = "petronarm-backend-data"
SECRET_NAME = "petronarm-backend-secrets"

_resolved = Path(__file__).resolve()
BACKEND_DIR = (_resolved.parents[2] / "backend") if len(_resolved.parents) > 2 else Path("/app")

app = modal.App(APP_NAME)
data_vol = modal.Volume.from_name(DATA_VOL_NAME, create_if_missing=True)
backend_secret = modal.Secret.from_name(SECRET_NAME)

backend_image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("libfreetype6", "libjpeg62-turbo")
    .pip_install_from_requirements(str(BACKEND_DIR / "requirements.txt"))
    .add_local_dir(
        str(BACKEND_DIR / "app"),
        remote_path="/app/app",
        copy=True,
        ignore=["**/__pycache__", "**/*.pyc", "graphify-out/**", "storage/reports/*.pdf"],
    )
)


@app.function(
    image=backend_image,
    cpu=0.5,
    memory=512,
    volumes={"/data": data_vol},
    secrets=[backend_secret],
    scaledown_window=300,
    max_containers=2,
    timeout=300,
)
@modal.asgi_app()
def fastapi_app():
    os.environ.setdefault("DEPLOYMENT_ENV", "production")
    os.environ.setdefault("CORS_ORIGINS", "https://petronarm-ai.pages.dev")
    os.environ.setdefault("CORS_ORIGIN_REGEX", r"^https://.*\.pages\.dev$")
    os.environ.setdefault("RATE_LIMIT_RPM", "60")
    os.environ.setdefault("LLM_RATE_LIMIT_RPM", "20")
    os.environ.setdefault("LANGSMITH_TRACING", "true")
    os.environ.setdefault("LANGSMITH_PROJECT", "PW-ADAPT-Agent-Demo")
    os.environ.setdefault("PETRONARM_REPORTS_DIR", "/data/reports")

    Path("/data/reports").mkdir(parents=True, exist_ok=True)
    if "/app" not in sys.path:
        sys.path.insert(0, "/app")

    from app.main import app as petronarm_fastapi

    return petronarm_fastapi
