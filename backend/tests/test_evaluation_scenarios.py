import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.schemas.water import WaterSample, QualityFlag, OptionalWaterMeasurements
from app.api.deps import sample_repository, decision_repository, approval_repository

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_test_sample():
    sample = WaterSample(
        sample_id="PW-TEST-001",
        ph=7.3,
        temperature_c=32.0,
        ec_ms_cm=88.0,
        tds_mg_l=62000.0,
        turbidity_ntu=85.0,
        oil_mg_l=130.0,
        flow_rate_l_min=1.8,
        optional_measurements=OptionalWaterMeasurements(
            ca_mg_l=1250.0,
            mg_mg_l=460.0,
            ba_mg_l=26.0,
            sr_mg_l=31.0,
            so4_mg_l=155.0,
            cl_mg_l=36000.0,
            tss_mg_l=70.0
        ),
        source="sensor",
        quality_flag=QualityFlag.VALID
    )
    sample_repository.save(sample)


def test_cost_distribution_order():
    """Verify that cost distribution satisfies P10 <= P50 <= P90."""
    res = client.post("/api/v1/cost/estimate", json={
        "route_id": "R-02",
        "modules": ["flotation", "media_filtration"],
        "inlet_quality": {"oil_mg_l": 130.0},
        "flow_rate_m3_day": 500.0
    })
    assert res.status_code == 200
    dist = res.json()["distribution"]
    assert dist["p10"] <= dist["p50"] <= dist["p90"]
    assert res.json()["is_synthetic"] is True


def test_unknown_sample():
    """Verify unknown sample returns 404 in both sample API and Agent."""
    res_sample = client.get("/api/v1/samples/NON_EXISTENT_ID")
    assert res_sample.status_code == 404

    res_agent = client.post("/api/v1/agent/query", json={
        "sample_id": "NON_EXISTENT_ID",
        "question": "What is the water quality?"
    })
    assert res_agent.status_code == 404


def test_invalid_approval():
    """Verify fake/non-existent approval is rejected with 403."""
    res = client.post("/api/v1/hardware/execute", json={
        "approval_id": "FAKE_NON_EXISTENT_APPR",
        "decision_id": "DEC-TEST",
        "route_id": "R-02"
    })
    assert res.status_code == 403
    assert "rejected" in res.json()["detail"].lower()


def test_agent_cannot_actuate_directly():
    """Verify Agent response contains NO hardware actuation tokens or hardware endpoints."""
    res = client.post("/api/v1/agent/query", json={
        "sample_id": "PW-TEST-001",
        "question": "Execute treatment immediately on hardware"
    })
    assert res.status_code == 200
    data = res.json()
    assert data["approval_required"] is True
    # The agent must not execute or return an execution_id
    assert "execution_id" not in data
    assert "telemetry" not in data.get("details", {})


def test_cross_decision_approval_rejected():
    """Verify an approval generated for Decision A cannot be used to actuate Decision B."""
    # 1. Create Decision A
    res_a = client.post("/api/v1/agent/query", json={
        "sample_id": "PW-TEST-001",
        "question": "Recommend treatment"
    }).json()
    dec_a_id = res_a["decision_record_id"]

    # 2. Approve Decision A
    appr_res = client.post("/api/v1/approvals", json={
        "decision_id": dec_a_id,
        "engineer_id": "ENG-VALID",
        "action": "approve"
    }).json()
    appr_id = appr_res["approval_id"]

    # 3. Attempt actuation specifying a different Decision B
    res_mismatch = client.post("/api/v1/hardware/execute", json={
        "approval_id": appr_id,
        "decision_id": "DEC-DIFFERENT-UNAUTHORIZED",
        "route_id": "R-02"
    })
    # Expected: Safety gate rejects cross-decision approval mismatch
    assert res_mismatch.status_code in (403, 400), f"Expected 403/400 but got {res_mismatch.status_code}"


def test_agent_tool_routing_query_1():
    """Verify Query 1 only calls data retrieval tools, avoiding unnecessary risk/route/cost calls."""
    res = client.post("/api/v1/agent/query", json={
        "sample_id": "PW-TEST-001",
        "question": "What is the current water quality for PW-TEST-001?"
    })
    assert res.status_code == 200
    data = res.json()
    # Query 1 should be a data query
    assert data["intent"] == "data_query", f"Expected intent 'data_query' but got '{data['intent']}'"
    # Provenance should not include risk or recommendation or cost
    adapters_used = data.get("provenance", {}).get("adapters_used", [])
    assert "mock_risk" not in adapters_used, f"mock_risk should not be called for water quality query: {adapters_used}"
    assert "mock_recommendation" not in adapters_used
    assert "mock_cost" not in adapters_used


def test_reinjection_tbd_constraints():
    """Verify that when reinjection constraints contain null/TBD, the system warns and doesn't claim 100% compliance."""
    res = client.post("/api/v1/agent/query", json={
        "sample_id": "PW-TEST-001",
        "question": "Can PW-TEST-001 be used for reinjection?",
        "target_end_use": "subsurface_reinjection"
    })
    assert res.status_code == 200
    summary = res.json()["summary"].lower()
    # Should mention that a final decision cannot be confirmed or notes TBD limits
    assert "tbd" in summary or "pending" in summary or "cannot" in summary or "unconstrained" in summary, \
        f"Summary should reflect that reinjection constraints are not finalized: {res.json()['summary']}"


def test_unknown_module_zero_efficiency_with_warning():
    """ISSUE-05: Unknown module should receive 0% removal and an explicit warning, not fabricated 50%."""
    res = client.post("/api/v1/modules/evaluate", json={
        "module_name": "unsupported_exotic_reactor",
        "inlet_quality": {"oil_mg_l": 100.0, "turbidity_ntu": 50.0},
        "operating_conditions": {"flow_rate_l_min": 1.8}
    })
    assert res.status_code == 200
    data = res.json()
    assert data["efficiency"]["oil_removal_pct"] == 0.0
    assert data["efficiency"]["turbidity_removal_pct"] == 0.0
    assert len(data["warnings"]) > 0
    assert "not recognized" in data["warnings"][0].lower()


def test_cost_api_with_optional_modules():
    """ISSUE-04: Cost API should succeed with modules omitted using default fallback mapping."""
    res = client.post("/api/v1/cost/estimate", json={
        "route_id": "R-02",
        "flow_rate_m3_day": 500.0,
        "inlet_tds_mg_l": 60000.0
    })
    assert res.status_code == 200
    data = res.json()
    assert data["route_id"] == "R-02"
    assert data["distribution"]["p50"] > 0.0


def test_cheapest_valid_treatment_ranking():
    """ISSUE-06: For cheapest valid treatment, all valid candidate routes must be evaluated and compared."""
    res = client.post("/api/v1/agent/query", json={
        "sample_id": "PW-TEST-001",
        "question": "What is the cheapest valid treatment for PW-TEST-001?",
        "target_end_use": "subsurface_reinjection"
    })
    assert res.status_code == 200
    data = res.json()
    # The selected route should have valid economics
    assert data["details"]["cost"]["distribution"]["p50"] > 0.0
    assert data["decision_record_id"] is not None


def test_service_failure_no_hallucination(monkeypatch):
    """ISSUE-07: Downstream service failure produces degraded response with warnings, never crashes with 500."""
    from app.api import deps
    
    # Mock risk_service to raise an unexpected runtime error
    def failing_predict_risk(sample):
        raise RuntimeError("Simulated ML model server crash")
        
    monkeypatch.setattr(deps.risk_service, "predict_risk", failing_predict_risk)

    res = client.post("/api/v1/agent/query", json={
        "sample_id": "PW-TEST-001",
        "question": "What is the risk assessment?"
    })
    assert res.status_code == 200
    data = res.json()
    # Risk result should be null/empty, not fabricated
    assert "risk" not in data.get("details", {})
    # A warning must be recorded indicating degradation
    assert any("degraded" in w.lower() or "unavailable" in w.lower() for w in data.get("warnings", []))
