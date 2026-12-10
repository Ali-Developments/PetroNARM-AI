import os
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.api.deps import get_service_registry, get_report_repository
from app.schemas.water import ExecutionMode
from app.schemas.report import ReportType

client = TestClient(app)


def test_scenario_data_profiles():
    """Verify all 4 coherent demo scenarios exist in repository."""
    scenarios = ["PW-001", "PW-002", "PW-003", "PW-004"]
    for sid in scenarios:
        res = client.post("/api/v1/agent/chat", json={
            "message": f"Report water parameters for {sid}",
            "sample_id": sid,
            "execution_mode": "DEMO"
        })
        assert res.status_code == 200
        data = res.json()
        assert data["sample_id"] == sid
        assert sid in data["reply"]


def test_intent_driven_tool_orchestration():
    """Verify tool selection executes only relevant tools based on query intent."""
    # 1. Water quality query only calls get_water_sample & validate_sample
    res_data = client.post("/api/v1/agent/chat", json={
        "message": "What is the turbidity and pH of PW-002?",
        "sample_id": "PW-002"
    })
    data1 = res_data.json()
    tools1 = [t["tool_name"] for t in data1["tool_events"]]
    assert "get_water_sample" in tools1
    assert "validate_sample" in tools1
    assert "estimate_treatment_cost" not in tools1
    assert "generate_engineering_report_pdf" not in tools1

    # 2. Risk query executes risk only (no SHAP, no cost)
    res_risk = client.post("/api/v1/agent/chat", json={
        "message": "Evaluate scaling and fouling hazard risk for PW-001",
        "sample_id": "PW-001"
    })
    data2 = res_risk.json()
    tools2 = [t["tool_name"] for t in data2["tool_events"]]
    assert "get_risk_prediction" in tools2
    assert "get_shap_explanation" not in tools2
    assert "estimate_treatment_cost" not in tools2

    # 3. Cost query executes route and cost
    res_cost = client.post("/api/v1/agent/chat", json={
        "message": "What are the treatment cost economics and daily savings for PW-001?",
        "sample_id": "PW-001"
    })
    data3 = res_cost.json()
    tools3 = [t["tool_name"] for t in data3["tool_events"]]
    assert "estimate_treatment_cost" in tools3


def test_dynamic_pdf_report_generation():
    """Verify PDF report generation via chat interaction for various report types."""
    res = client.post("/api/v1/agent/chat", json={
        "message": "Generate a full engineering assessment report as PDF for PW-001",
        "sample_id": "PW-001",
        "user_id": "chief_engineer"
    })
    assert res.status_code == 200
    data = res.json()
    assert data["downloadable_report"] is not None
    rep = data["downloadable_report"]
    assert rep["report_id"].startswith("REP-")
    assert rep["page_count"] >= 1
    assert "download" in rep["download_url"]
    assert "Executive Summary" in rep["sections_included"]

    # Verify report is listed in report repository
    report_id = rep["report_id"]
    res_list = client.get("/api/v1/agent/reports", headers={"X-User-ID": "chief_engineer"})
    assert res_list.status_code == 200
    reports = res_list.json()
    assert any(r["report_id"] == report_id for r in reports)


def test_secure_report_download():
    """Verify access-controlled PDF download endpoint with operator RBAC."""
    # 1. Generate report as Operator A
    res_gen = client.post("/api/v1/agent/chat", json={
        "message": "Generate techno-economic cost evaluation PDF for PW-001",
        "sample_id": "PW-001",
        "user_id": "operator_alpha"
    })
    rep = res_gen.json()["downloadable_report"]
    report_id = rep["report_id"]

    # 2. Operator B tries to download Operator A's report -> 403 Forbidden
    res_b = client.get(f"/api/v1/agent/reports/{report_id}/download", headers={"X-User-ID": "operator_beta"})
    assert res_b.status_code == 403

    # 3. Operator A downloads their report -> 200 OK with PDF bytes
    res_a = client.get(f"/api/v1/agent/reports/{report_id}/download", headers={"X-User-ID": "operator_alpha"})
    assert res_a.status_code == 200
    assert res_a.headers["content-type"] == "application/pdf"
    assert len(res_a.content) > 1000

    # 4. Admin downloads any report -> 200 OK
    res_adm = client.get(f"/api/v1/agent/reports/{report_id}/download", headers={"X-User-ID": "admin"})
    assert res_adm.status_code == 200


def test_cross_operator_conversation_isolation():
    """Verify RBAC session isolation stops unauthorized cross-operator session inspection."""
    # 1. Operator A starts conversation
    res_chat = client.post("/api/v1/agent/chat", json={
        "message": "Analyze secret test well pad sample PW-002",
        "sample_id": "PW-002",
        "user_id": "operator_alpha"
    })
    conv_id = res_chat.json()["conversation_id"]

    # 2. Operator B attempts to inspect transcript -> 403 Forbidden
    res_leak = client.get(f"/api/v1/agent/conversations/{conv_id}", headers={"X-User-ID": "operator_beta"})
    assert res_leak.status_code == 403
    assert "Access denied" in res_leak.json()["detail"]

    # 3. Operator A inspects transcript -> 200 OK
    res_own = client.get(f"/api/v1/agent/conversations/{conv_id}", headers={"X-User-ID": "operator_alpha"})
    assert res_own.status_code == 200
    assert len(res_own.json()["messages"]) >= 2

    # 4. Operator B attempts to delete Operator A's session -> 403 Forbidden
    res_del_bad = client.delete(f"/api/v1/agent/conversations/{conv_id}", headers={"X-User-ID": "operator_beta"})
    assert res_del_bad.status_code == 403


def test_demo_vs_real_mode_isolation():
    """Verify REAL mode reports NOT_CONFIGURED when real models are missing and never silently falls back."""
    # Chat with explicit REAL mode
    res_real = client.post("/api/v1/agent/chat", json={
        "message": "Evaluate risks for PW-001 in real mode",
        "sample_id": "PW-001",
        "execution_mode": "REAL"
    })
    assert res_real.status_code == 200
    data = res_real.json()
    assert data["execution_mode"] == "REAL"
    assert "NOT_CONFIGURED" in data["reply"]
    assert "REAL MODE" in data["reply"]


def test_model_registry_status_and_mode_toggle():
    """Verify ServiceRegistry status endpoint and mode switching."""
    # 1. Get registry status
    res_stat = client.get("/api/v1/agent/registry/status")
    assert res_stat.status_code == 200
    data = res_stat.json()
    assert "slots" in data
    assert "risk" in data["slots"]
    assert data["slots"]["risk"]["team"] == "Rana & Hesham"
    assert data["slots"]["module"]["team"] == "Ahmed & Aya"
    assert data["slots"]["recommendation"]["team"] == "Nada & Rana"
    assert data["slots"]["explainability"]["team"] == "Ali & Roya"
    assert data["slots"]["cost"]["team"] == "Ali & Roya"

    # 2. Toggle mode to REAL
    res_toggle = client.post("/api/v1/agent/registry/mode?mode=REAL")
    assert res_toggle.status_code == 200
    assert res_toggle.json()["mode"] == "REAL"

    # 3. Toggle mode back to DEMO
    res_demo = client.post("/api/v1/agent/registry/mode?mode=DEMO")
    assert res_demo.status_code == 200
    assert res_demo.json()["mode"] == "DEMO"

