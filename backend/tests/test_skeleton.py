import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["adapters"]["risk"] == "mock"
    assert data["adapters"]["hardware"] == "mock"
    assert data["safety_interlocks_active"] is True


def test_get_mock_sample():
    response = client.get("/api/v1/samples/PW-001")
    assert response.status_code == 200
    sample = response.json()
    assert sample["sample_id"] == "PW-001"
    assert sample["oil_mg_l"] == 120.0
    assert sample["turbidity_ntu"] == 82.0


def test_ingest_sample_validation():
    payload = {
        "sample_id": "PW-TEST-01",
        "ph": 7.4,
        "oil_mg_l": 55.0,
        "turbidity_ntu": 40.0,
        "tds_mg_l": 50000.0
    }
    response = client.post("/api/v1/samples", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["quality_flag"] == "valid"
    assert data["is_valid_for_inference"] is True


def test_risk_prediction_mock():
    response = client.post("/api/v1/risk/predict", json={"sample_id": "PW-001"})
    assert response.status_code == 200
    risk = response.json()
    assert risk["risk_level"] == "high"
    assert risk["risk_score"] > 0.8
    assert "oil_fouling" in risk["risk_types"]
    assert risk["is_synthetic"] is True
    assert risk["model_version"] == "mock-v1"


def test_module_evaluation_mock():
    payload = {
        "module_name": "flotation",
        "inlet_quality": {
            "oil_mg_l": 120.0,
            "turbidity_ntu": 82.0
        },
        "operating_conditions": {
            "flow_rate_l_min": 1.8
        }
    }
    response = client.post("/api/v1/modules/evaluate", json=payload)
    assert response.status_code == 200
    module_res = response.json()
    assert module_res["module_name"] == "flotation"
    assert module_res["predicted_outlet_quality"]["oil_mg_l"] < 120.0
    assert module_res["is_synthetic"] is True


def test_route_evaluation_mock():
    payload = {
        "sample_id": "PW-001",
        "target_end_use": "subsurface_reinjection"
    }
    response = client.post("/api/v1/routes/evaluate", json=payload)
    assert response.status_code == 200
    route_res = response.json()
    assert len(route_res["valid_routes"]) > 0
    assert len(route_res["rejected_routes"]) > 0
    # First valid route should satisfy reinjection constraints
    assert route_res["valid_routes"][0]["route_id"] == "R-02"
    assert route_res["is_synthetic"] is True


def test_cost_estimation_mock():
    payload = {
        "route_id": "R-02",
        "modules": ["flotation", "media_filtration"],
        "inlet_quality": {"oil_mg_l": 120.0},
        "flow_rate_m3_day": 500.0
    }
    response = client.post("/api/v1/cost/estimate", json=payload)
    assert response.status_code == 200
    cost_res = response.json()
    assert cost_res["distribution"]["p50"] > 0.0
    assert cost_res["economic_comparison"]["daily_savings_usd"] > 0.0
    assert cost_res["is_synthetic"] is True


def test_explain_risk_mock_shap():
    response = client.post("/api/v1/explain/risk", json={"sample_id": "PW-001"})
    assert response.status_code == 200
    shap_res = response.json()
    assert len(shap_res["top_features"]) > 0
    assert shap_res["is_synthetic"] is True


def test_agent_query_full_advisory():
    payload = {
        "sample_id": "PW-001",
        "question": "What treatment do you recommend?",
        "target_end_use": "subsurface_reinjection"
    }
    response = client.post("/api/v1/agent/query", json=payload)
    assert response.status_code == 200
    res = response.json()
    assert res["approval_required"] is True
    assert res["decision_record_id"] is not None
    assert "Route R-02" in res["summary"]
    assert res["provenance"]["is_synthetic"] is True
    assert "mock_recommendation" in res["provenance"]["adapters_used"]


def test_safety_gate_hardware_without_approval():
    # Attempt execution with a bogus or missing approval
    payload = {
        "approval_id": "NON_EXISTENT_APPROVAL",
        "decision_id": "DEC-999",
        "route_id": "R-02"
    }
    response = client.post("/api/v1/hardware/execute", json=payload)
    # Must be blocked by safety interlock gate with 403 Forbidden
    assert response.status_code == 403
    assert "rejected" in response.json()["detail"].lower()


def test_safety_gate_hardware_with_valid_approval():
    # 1. Run agent query to generate decision
    agent_res = client.post("/api/v1/agent/query", json={
        "sample_id": "PW-001",
        "question": "Recommend treatment"
    }).json()
    decision_id = agent_res["decision_record_id"]

    # 2. Engineer approves decision
    appr_payload = {
        "decision_id": decision_id,
        "engineer_id": "ENG-402",
        "action": "approve",
        "comments": "Approved for pilot train execution",
        "signature_token": "token_verified_eng402"
    }
    appr_res = client.post("/api/v1/approvals", json=appr_payload)
    assert appr_res.status_code == 200
    approval_id = appr_res.json()["approval_id"]
    assert appr_res.json()["hardware_execution_authorized"] is True

    # 3. Hardware execution succeeds with approval
    exec_payload = {
        "approval_id": approval_id,
        "decision_id": decision_id,
        "route_id": "R-02"
    }
    hw_res = client.post("/api/v1/hardware/execute", json=exec_payload)
    assert hw_res.status_code == 200
    hw_data = hw_res.json()
    assert hw_data["status"] == "RUNNING"
    assert hw_data["telemetry"]["interlocks_normal"] is True
    assert hw_data["is_synthetic"] is True
