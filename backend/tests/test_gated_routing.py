"""Focused regression tests for gated intent classification, tool planning,
duplicate-LLM guard, provider preservation, and response metadata."""
from fastapi.testclient import TestClient
from app.main import app
from app.agent.planner import filter_approved_tools, plan_intent

client = TestClient(app)


def _tool_names(res_json: dict) -> list[str]:
    return [t["tool_name"] for t in res_json.get("tool_events", [])]


def test_a_casual_arabic_greeting_zero_tools():
    res = client.post("/api/v1/agent/chat", json={"message": "ازيك", "sample_id": "PW-001"})
    assert res.status_code == 200
    data = res.json()
    assert data["intent"] == "casual"
    assert data["needs_tools"] is False
    assert data["selected_tools"] == []
    assert data["sample_id"] == ""
    assert data["tool_events"] == []
    assert data["warnings"] == []
    assert data["confidence"] >= 0.70


def test_b_casual_english_hello_zero_tools():
    res = client.post("/api/v1/agent/chat", json={"message": "Hello", "sample_id": "PW-001"})
    assert res.status_code == 200
    data = res.json()
    assert data["intent"] == "casual"
    assert data["needs_tools"] is False
    assert data["selected_tools"] == []
    assert data["sample_id"] == ""
    assert data["tool_events"] == []
    assert data["warnings"] == []


def test_c_domain_knowledge_what_is_ec_zero_tools():
    res = client.post("/api/v1/agent/chat", json={"message": "What is EC?", "sample_id": "PW-001"})
    assert res.status_code == 200
    data = res.json()
    assert data["intent"] == "domain_knowledge"
    assert data["needs_tools"] is False
    assert data["selected_tools"] == []
    assert data["sample_id"] == ""
    assert data["tool_events"] == []
    assert data["warnings"] == []


def test_domain_knowledge_arabic_and_english_prompts():
    prompts = [
        "إيه الفرق بين TDS وTSS وإزاي بيأثروا على معالجة المياه المنتجة؟",
        "Explain the working principle of a hydrocyclone.",
        "هل ينفع نستخدم Reverse Osmosis مع مياه ملوحتها 150,000 mg/L؟",
        "ما هي المياه المنتجة؟",
    ]
    for q in prompts:
        res = client.post("/api/v1/agent/chat", json={"message": q, "sample_id": "PW-001"})
        assert res.status_code == 200
        data = res.json()
        assert data["intent"] == "domain_knowledge", f"Failed for {q}: {data['intent']}"
        assert data["needs_tools"] is False
        assert data["sample_id"] == ""
        assert data["tool_events"] == []


def test_analyze_my_water_sample_without_id_routes_to_clarification():
    res = client.post("/api/v1/agent/chat", json={"message": "Analyze my water sample.", "sample_id": "PW-001"})
    assert res.status_code == 200
    data = res.json()
    assert data["intent"] == "clarification"
    assert data["needs_tools"] is False
    assert data["response_source"] == "deterministic"
    assert data["tool_events"] == []


def test_direct_llm_mode_with_default_provider_returns_deterministic_notice():
    res = client.post(
        "/api/v1/agent/chat",
        json={"message": "Explain TDS vs TSS", "copilot_mode": "direct_llm", "provider": "default"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["copilot_mode"] == "direct_llm"
    assert data["intent"] == "direct_llm"
    assert data["needs_tools"] is False
    assert data["response_source"] == "deterministic"
    assert data["llm_call_count"] == 0


def test_d_risk_question_executes_risk_tools_only():
    res = client.post("/api/v1/agent/chat", json={"message": "What is the risk level of PW-001?", "sample_id": "PW-001"})
    assert res.status_code == 200
    data = res.json()
    assert data["intent"] == "risk_assessment"
    assert data["needs_tools"] is True
    assert set(_tool_names(data)) == {"get_water_sample", "validate_sample", "get_risk_prediction"}


def test_e_shap_question_executes_shap_tools_only():
    res = client.post("/api/v1/agent/chat", json={"message": "Explain SHAP for PW-001", "sample_id": "PW-001"})
    assert res.status_code == 200
    data = res.json()
    assert data["intent"] == "shap_explanation"
    assert data["needs_tools"] is True
    assert set(_tool_names(data)) == {"get_water_sample", "validate_sample", "get_shap_explanation"}


def test_f_treatment_routes_executes_route_tools_only():
    res = client.post("/api/v1/agent/chat", json={"message": "Compare treatment routes for PW-001", "sample_id": "PW-001"})
    assert res.status_code == 200
    data = res.json()
    assert data["intent"] == "treatment_routes"
    assert data["needs_tools"] is True
    assert set(_tool_names(data)) == {"get_water_sample", "validate_sample", "get_feasible_routes"}


def test_cost_estimation_executes_cost_tools_only():
    res = client.post("/api/v1/agent/chat", json={"message": "Estimate the treatment cost for PW-001", "sample_id": "PW-001"})
    assert res.status_code == 200
    data = res.json()
    assert data["intent"] == "cost_estimation"
    assert data["needs_tools"] is True
    assert set(_tool_names(data)) == {"get_water_sample", "validate_sample", "estimate_treatment_cost"}


def test_g_complete_engineering_report_executes_complete_advisory():
    res = client.post(
        "/api/v1/agent/chat",
        json={"message": "Generate a complete engineering report for PW-001", "sample_id": "PW-001"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["intent"] == "complete_advisory"
    assert data["needs_tools"] is True
    tools = set(_tool_names(data))
    assert {
        "get_water_sample",
        "validate_sample",
        "get_risk_prediction",
        "get_shap_explanation",
        "get_feasible_routes",
        "estimate_treatment_cost",
        "generate_engineering_report_pdf",
    }.issubset(tools)
    assert data["downloadable_report"] is not None


def test_h_unknown_sample_id_returns_explicit_error_without_fabrication():
    res = client.post("/api/v1/agent/chat", json={"message": "Analyze PW-999999", "sample_id": "PW-001"})
    assert res.status_code == 200
    data = res.json()
    assert "PW-999999" in data["reply"]
    assert "not found" in data["reply"].lower()
    assert "get_risk_prediction" not in _tool_names(data)
    assert "get_feasible_routes" not in _tool_names(data)


def test_low_confidence_routes_to_clarification_without_tools():
    res = client.post("/api/v1/agent/chat", json={"message": "xyzzy foobar baz", "sample_id": "PW-001"})
    assert res.status_code == 200
    data = res.json()
    assert data["intent"] == "clarification"
    assert data["needs_tools"] is False
    assert data["tool_events"] == []
    assert data["confidence"] < 0.70


def test_active_sample_not_used_when_omitted_from_query():
    res = client.post("/api/v1/agent/chat", json={"message": "What is the risk level?", "sample_id": "PW-001"})
    assert res.status_code == 200
    data = res.json()
    assert data["intent"] == "clarification"
    assert data["needs_tools"] is False
    assert data["tool_events"] == []


def test_response_metadata_fields_present():
    res = client.post("/api/v1/agent/chat", json={"message": "ازيك", "sample_id": "PW-001"})
    assert res.status_code == 200
    data = res.json()
    for field in ("intent", "confidence", "needs_tools", "selected_tools", "skipped_tools", "provider", "model", "llm_call_count"):
        assert field in data
    assert data["llm_call_count"] == 0


def test_unapproved_tool_is_rejected_by_registry():
    approved, rejected = filter_approved_tools(["get_water_sample", "drop_database_tool"])
    assert approved == ["get_water_sample"]
    assert rejected == ["drop_database_tool"]


def test_planner_returns_validated_structured_object():
    plan = plan_intent("ازيك")
    assert plan.intent == "casual"
    assert plan.needs_tools is False
    assert plan.required_tools == []
    assert plan.sample_id is None
    assert plan.confidence >= 0.70


def test_arabic_and_mixed_sample_id_risk_queries():
    queries = [
        "ما مستوى خطورة PW-001؟",
        "ما درجة خطورة pw-001؟",
        "حلل مخاطر العينة PW-001",
        "What is the risk level of PW-001?",
        "اشرحلي عوامل الخطر في sample PW-001",
        "ما مستوى خطورة PW_001؟",
    ]
    for q in queries:
        res = client.post("/api/v1/agent/chat", json={"message": q, "sample_id": "PW-002"})
        assert res.status_code == 200, f"Failed for {q}"
        data = res.json()
        assert data["intent"] == "risk_assessment", f"Wrong intent for {q}: {data['intent']}"
        assert data["needs_tools"] is True, f"needs_tools False for {q}"
        assert data["sample_id"] == "PW-001", f"Wrong sample_id for {q}: {data['sample_id']}"
        assert set(_tool_names(data)) == {"get_water_sample", "validate_sample", "get_risk_prediction"}

