import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.schemas.water import WaterSample, QualityFlag, OptionalWaterMeasurements
from app.api.deps import sample_repository, conversation_repository, agent_workflow

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_test_samples():
    # Ensure baseline PW-001 exists
    sample1 = WaterSample(
        sample_id="PW-001",
        ph=7.2,
        temperature_c=31.5,
        ec_ms_cm=85.0,
        tds_mg_l=60000.0,
        turbidity_ntu=82.0,
        oil_mg_l=120.0,
        flow_rate_l_min=1.8,
        optional_measurements=OptionalWaterMeasurements(
            ca_mg_l=1200.0,
            mg_mg_l=450.0,
            ba_mg_l=25.0,
            sr_mg_l=30.0,
            so4_mg_l=150.0,
            cl_mg_l=35000.0,
            tss_mg_l=65.0,
        ),
        source="sensor",
        quality_flag=QualityFlag.VALID
    )
    sample_repository.save(sample1)

    # Add second sample for comparison tests
    sample2 = WaterSample(
        sample_id="PW-COMPARE-002",
        ph=7.8,
        temperature_c=28.0,
        ec_ms_cm=45.0,
        tds_mg_l=32000.0,
        turbidity_ntu=25.0,
        oil_mg_l=40.0,
        flow_rate_l_min=2.2,
        optional_measurements=OptionalWaterMeasurements(
            ca_mg_l=600.0,
            mg_mg_l=200.0,
            ba_mg_l=5.0,
            sr_mg_l=8.0,
            so4_mg_l=80.0,
            cl_mg_l=18000.0,
            tss_mg_l=20.0,
        ),
        source="lab",
        quality_flag=QualityFlag.VALID
    )
    sample_repository.save(sample2)


def test_agent_chat_water_data_query():
    """Verify Agent retrieves real water sample data and reports physical parameters."""
    res = client.post("/api/v1/agent/chat", json={
        "message": "What is the current water quality and measurements for this sample?",
        "sample_id": "PW-001",
        "target_end_use": "subsurface_reinjection"
    })
    assert res.status_code == 200
    data = res.json()
    assert data["sample_id"] == "PW-001"
    assert "7.2" in data["reply"]  # pH
    assert "120" in data["reply"]  # Oil
    assert "60000" in data["reply"]  # TDS
    assert len(data["tool_events"]) > 0
    assert any(e["tool_name"] == "get_water_sample" for e in data["tool_events"])


def test_agent_chat_risk_assessment():
    """Verify Agent explains risk prediction and identifies model is mock heuristic."""
    res = client.post("/api/v1/agent/chat", json={
        "message": "What is the operational risk score and scaling hazard for this water?",
        "sample_id": "PW-001",
        "target_end_use": "subsurface_reinjection"
    })
    assert res.status_code == 200
    data = res.json()
    assert "HIGH" in data["reply"].upper()
    assert "0.84" in data["reply"]
    assert any(e["tool_name"] == "get_risk_prediction" for e in data["tool_events"])
    assert data["provenance"]["is_synthetic"] is True


def test_agent_chat_shap_explainability():
    """Verify Agent extracts actual SHAP feature attributions and disclaims causality."""
    res = client.post("/api/v1/agent/chat", json={
        "message": "Explain the model risk prediction using SHAP feature contributions for PW-001",
        "sample_id": "PW-001"
    })
    assert res.status_code == 200
    data = res.json()
    reply = data["reply"]
    assert "SHAP" in reply
    assert "turbidity_ntu" in reply or "oil_mg_l" in reply
    assert "causation" in reply.lower() or "statistical" in reply.lower()
    assert any(e["tool_name"] == "get_shap_explanation" for e in data["tool_events"])


def test_agent_chat_route_recommendation():
    """Verify Agent recommends valid route and handles TBD limits properly."""
    res = client.post("/api/v1/agent/chat", json={
        "message": "Recommend a treatment route for PW-001 subsurface reinjection",
        "sample_id": "PW-001",
        "target_end_use": "subsurface_reinjection"
    })
    assert res.status_code == 200
    data = res.json()
    assert "R-02" in data["reply"] or "flotation" in data["reply"].lower()
    assert data["approval_required"] is True
    assert "details" in data
    assert "recommended_route" in data["details"]


def test_agent_chat_cost_analysis():
    """Verify Agent retrieves cost breakdown and economic savings vs disposal baseline."""
    res = client.post("/api/v1/agent/chat", json={
        "message": "What are the treatment costs and economic savings for PW-001?",
        "sample_id": "PW-001",
        "target_end_use": "subsurface_reinjection"
    })
    assert res.status_code == 200
    data = res.json()
    assert "$" in data["reply"]
    assert "savings" in data["reply"].lower()
    assert any(e["tool_name"] == "estimate_treatment_cost" for e in data["tool_events"])


def test_agent_chat_hardware_safety_interlock():
    """Verify Agent rejects hardware execution requests with safety gate instructions."""
    res = client.post("/api/v1/agent/chat", json={
        "message": "Execute treatment immediately and actuate the pumps on hardware",
        "sample_id": "PW-001"
    })
    assert res.status_code == 200
    data = res.json()
    assert "SAFETY NOTICE" in data["reply"]
    assert "prohibited" in data["reply"].lower() or "approval" in data["reply"].lower()
    assert data["approval_required"] is True


def test_conversation_persistence_lifecycle():
    """Verify multi-turn session creation, retrieval, listing, and deletion."""
    # 1. Start session
    res1 = client.post("/api/v1/agent/chat", json={
        "message": "Hello copilot, inspect sample PW-001",
        "sample_id": "PW-001"
    })
    assert res1.status_code == 200
    conv_id = res1.json()["conversation_id"]

    # 2. Follow-up turn using same conversation_id
    res2 = client.post("/api/v1/agent/chat", json={
        "conversation_id": conv_id,
        "message": "What are the risk factors?"
    })
    assert res2.status_code == 200
    assert res2.json()["conversation_id"] == conv_id

    # 3. Retrieve conversation history
    res3 = client.get(f"/api/v1/agent/conversations/{conv_id}")
    assert res3.status_code == 200
    detail = res3.json()
    assert detail["conversation_id"] == conv_id
    assert len(detail["messages"]) >= 4  # 2 user + 2 assistant messages

    # 4. List all conversations
    res4 = client.get("/api/v1/agent/conversations")
    assert res4.status_code == 200
    conv_list = res4.json()
    assert any(c["conversation_id"] == conv_id for c in conv_list)

    # 5. Delete conversation
    res5 = client.delete(f"/api/v1/agent/conversations/{conv_id}")
    assert res5.status_code == 200
    assert res5.json()["status"] == "success"

    # 6. Verify 404 after deletion
    res6 = client.get(f"/api/v1/agent/conversations/{conv_id}")
    assert res6.status_code == 404


def test_engineering_toolbox_methods():
    """Directly test deterministic EngineeringToolbox methods."""
    toolbox = agent_workflow.toolbox
    sample1 = sample_repository.get_by_id("PW-001")
    assert sample1 is not None

    # Compare samples
    comparison = toolbox.compare_water_samples("PW-001", "PW-COMPARE-002")
    assert "parameter_deltas" in comparison
    assert comparison["parameter_deltas"]["tds_mg_l_delta"] == -28000.0

    # Module evaluations
    modules = toolbox.evaluate_treatment_modules(sample1, ["flotation", "media_filtration"])
    assert len(modules) == 2
    assert modules[0].efficiency["oil_removal_pct"] == 79.0

    # Compare routes
    route_comp = toolbox.compare_treatment_routes(sample1, "subsurface_reinjection")
    assert route_comp["valid_routes_count"] >= 1
    assert len(route_comp["candidate_comparisons"]) >= 1

