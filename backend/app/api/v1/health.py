import os
from pathlib import Path
from fastapi import APIRouter

router = APIRouter(tags=["Health"])


def _provider_config_summary() -> dict:
    deployment_env = os.getenv("DEPLOYMENT_ENV", "development").strip().lower()
    return {
        "groq": {
            "configured": bool(os.getenv("GROQ_API_KEY", "").strip()),
            "transport": "cloud_api",
        },
        "openrouter": {
            "configured": bool(os.getenv("OPENROUTER_API_KEY", "").strip()),
            "transport": "cloud_api",
        },
        "karnak": {
            "configured": bool(os.getenv("KARNAK_INFERENCE_URL", "").strip()) or deployment_env != "production",
            "transport": "modal_gpu" if os.getenv("KARNAK_INFERENCE_URL", "").strip() else "local_ollama",
        },
        "petronarm": {
            "configured": bool(os.getenv("PETRONARM_INFERENCE_URL", "").strip()) or deployment_env != "production",
            "transport": "modal_gpu" if os.getenv("PETRONARM_INFERENCE_URL", "").strip() else "local_ollama",
        },
        "default": {
            "configured": True,
            "transport": "deterministic_local",
        },
    }


@router.get("/health")
def get_health():
    deployment_env = os.getenv("DEPLOYMENT_ENV", "development").strip().lower()
    return {
        "status": "ok",
        "service": "PetroNARM AI Backend",
        "version": "1.0.0",
        "environment": deployment_env,
        "public_access": True,
        "admin_auth_configured": bool(
            os.getenv("PETRONARM_ADMIN_TOKEN", "").strip()
            or os.getenv("PETRONARM_ACCESS_TOKEN", "").strip()
        ),
        "inference_shutdown": os.getenv("INFERENCE_SHUTDOWN", "false").strip().lower() == "true",
        "adapters": {
            "risk": "mock",
            "modules": "mock",
            "recommendation": "mock",
            "cost": "mock",
            "explainability": "mock",
            "hardware": "mock",
        },
        "providers": _provider_config_summary(),
        "safety_interlocks_active": True,
    }


@router.get("/ready")
def get_readiness():
    reports_dir = Path(os.getenv("PETRONARM_REPORTS_DIR", str(Path(__file__).resolve().parents[2] / "storage" / "reports")))
    storage_writable = False
    try:
        reports_dir.mkdir(parents=True, exist_ok=True)
        probe = reports_dir / ".ready_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        storage_writable = True
    except Exception:
        storage_writable = False

    return {
        "ready": storage_writable,
        "storage_writable": storage_writable,
        "providers": _provider_config_summary(),
    }
