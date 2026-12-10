import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.llm_provider import ModalChatModel, get_llm


def test_health_and_readiness_endpoints():
    client = TestClient(app)
    h = client.get("/api/v1/health")
    assert h.status_code == 200
    body = h.json()
    assert body["status"] == "ok"
    assert body["safety_interlocks_active"] is True
    assert "providers" in body

    r = client.get("/api/v1/ready")
    assert r.status_code == 200
    rbody = r.json()
    assert rbody["ready"] is True
    assert rbody["storage_writable"] is True


def test_public_access_and_admin_auth_enforcement(monkeypatch):
    monkeypatch.setenv("PETRONARM_ADMIN_TOKEN", "admin-secret-token-123")
    client = TestClient(app)

    # Public dashboard & samples endpoints must work WITHOUT any manual access token
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/samples").status_code == 200

    # Administrative / sensitive endpoints MUST require admin token
    unauth = client.post("/api/v1/agent/registry/mode?mode=DEMO")
    assert unauth.status_code == 401
    # Verify CORS header is still attached on 401 error responses (outermost CORSMiddleware!)
    unauth_cors = client.post(
        "/api/v1/agent/registry/mode?mode=DEMO",
        headers={"Origin": "https://petronarm-ai.pages.dev"},
    )
    assert unauth_cors.status_code == 401
    assert unauth_cors.headers.get("access-control-allow-origin") == "https://petronarm-ai.pages.dev"

    # Valid X-Admin-Token succeeds
    ok = client.post(
        "/api/v1/agent/registry/mode?mode=DEMO",
        headers={"X-Admin-Token": "admin-secret-token-123"},
    )
    assert ok.status_code == 200


def test_emergency_inference_shutdown(monkeypatch):
    monkeypatch.setenv("INFERENCE_SHUTDOWN", "true")
    client = TestClient(app)
    resp = client.post(
        "/api/v1/agent/chat",
        json={"message": "hello", "provider": "default"},
        headers={"Origin": "https://petronarm-ai.pages.dev"},
    )
    assert resp.status_code == 503
    assert resp.headers.get("access-control-allow-origin") == "https://petronarm-ai.pages.dev"


def test_byok_mode_never_silently_falls_back_to_default(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "server-default-key")
    from app.services.llm_provider import use_request_provider_credentials

    with use_request_provider_credentials(api_key="", key_mode="byok"):
        with pytest.raises(ValueError, match="BYOK"):
            get_llm(provider="groq")


def test_payload_size_guard(monkeypatch):
    monkeypatch.setenv("MAX_REQUEST_BYTES", "100")
    client = TestClient(app)
    resp = client.post(
        "/api/v1/agent/chat",
        content="x" * 200,
        headers={"Content-Type": "application/json", "Content-Length": "200"},
    )
    assert resp.status_code == 413


def test_rate_limit_enforcement_in_production(monkeypatch):
    monkeypatch.setenv("DEPLOYMENT_ENV", "production")
    monkeypatch.setenv("RATE_LIMIT_RPM", "2")
    client = TestClient(app)
    headers = {"X-Forwarded-For": "203.0.113.77"}
    assert client.get("/api/v1/samples", headers=headers).status_code == 200
    assert client.get("/api/v1/samples", headers=headers).status_code == 200
    third = client.get("/api/v1/samples", headers=headers)
    assert third.status_code == 429
    assert "Retry-After" in third.headers


def test_modal_provider_routing_and_telemetry(monkeypatch):
    monkeypatch.setenv("PETRONARM_INFERENCE_URL", "https://example--petronarm-chat.modal.run")
    monkeypatch.setenv("MODAL_AUTH_TOKEN", "modal-secret-xyz")

    llm, provider, model_name = get_llm(provider="petronarm", model="petronarm:pilot")
    assert provider == "petronarm"
    assert model_name == "petronarm:pilot"
    assert isinstance(llm, ModalChatModel)

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "model": "petronarm:pilot",
        "choices": [{"message": {"role": "assistant", "content": "TDS measures dissolved salts."}}],
        "usage": {"prompt_tokens": 24, "completion_tokens": 8},
        "timings": {"predicted_ms": 200.0, "predicted_per_second": 40.0, "model_load_ms": 1800.0, "cold_start": True},
    }

    with patch("httpx.Client.post", return_value=mock_resp) as mock_post:
        res = llm.invoke("What is TDS?")
        assert res.content == "TDS measures dissolved salts."
        assert res.response_metadata["provider_transport"] == "modal_gpu"
        assert res.response_metadata["cold_start"] is True
        assert res.usage_metadata["output_tokens"] == 8
        _, kwargs = mock_post.call_args
        assert kwargs["headers"]["Authorization"] == "Bearer modal-secret-xyz"


def test_production_mode_fails_cleanly_without_modal_url(monkeypatch):
    monkeypatch.setenv("DEPLOYMENT_ENV", "production")
    monkeypatch.delenv("KARNAK_INFERENCE_URL", raising=False)
    with pytest.raises(RuntimeError, match="KARNAK_INFERENCE_URL"):
        get_llm(provider="karnak")


def test_deployment_artifacts_exist():
    backend_root = Path(__file__).resolve().parents[1]
    repo_root = backend_root.parent
    frontend_root = repo_root / "frontend"
    assert (backend_root / "Dockerfile").is_file()
    assert (backend_root / ".dockerignore").is_file()
    assert (repo_root / ".env.example").is_file()
    assert (repo_root / "deploy" / "modal" / "modal_backend_app.py").is_file()
    assert (repo_root / "deploy" / "modal" / "modal_llm_service.py").is_file()
    assert (repo_root / "deploy" / "cloudflare" / "_headers").is_file()
    assert (frontend_root / "dashboard.html").is_file()
    assert (frontend_root / "index.html").is_file()
    assert not (frontend_root / "vercel.json").exists()
