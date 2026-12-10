import os
from typing import List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import FileResponse

from app.api.deps import (
    get_agent_workflow,
    get_conversation_repository,
    get_report_repository,
    get_service_registry,
)
from app.agent.graph import AgentWorkflowEngine
from app.agent.state import AgentState
from app.repositories.in_memory.conversation_repo import InMemoryConversationRepository
from app.repositories.in_memory.report_repo import InMemoryReportRepository
from app.schemas.agent import (
    AgentChatRequest,
    AgentChatResponse,
    AgentChatMessageSchema,
    AgentQueryRequest,
    AgentQueryResponse,
    ConversationDetailResponse,
    ConversationSummary,
    ToolEventSchema,
)
from app.schemas.report import ReportMetadata
from app.schemas.water import ExecutionMode
from pydantic import BaseModel
from app.services.llm_provider import use_request_provider_credentials
from app.services.registry import ServiceRegistry

router = APIRouter(prefix="/agent", tags=["AI Copilot Agent"])


class ProviderTestRequest(BaseModel):
    provider: str
    key_mode: str = "default"


@router.post("/providers/test")
def test_provider_connection(
    payload: ProviderTestRequest,
    x_provider_api_key: Optional[str] = Header(None, alias="X-Provider-API-Key"),
):
    """Test connectivity for Groq or OpenRouter using either Default server key or session BYOK key."""
    import httpx

    prov = (payload.provider or "").strip().lower()
    mode = (payload.key_mode or "default").strip().lower()
    if prov not in ("groq", "openrouter"):
        raise HTTPException(status_code=400, detail="Connection test supports 'groq' or 'openrouter'.")
    if mode not in ("default", "byok"):
        raise HTTPException(status_code=400, detail="key_mode must be 'default' or 'byok'.")

    if mode == "byok":
        api_key = (x_provider_api_key or "").strip()
        if not api_key:
            return {"ok": False, "provider": prov, "key_mode": mode, "message": "No personal API key provided."}
    else:
        api_key = os.getenv("GROQ_API_KEY" if prov == "groq" else "OPENROUTER_API_KEY", "").strip()
        if not api_key:
            return {"ok": False, "provider": prov, "key_mode": mode, "message": "Default server API key is not configured."}

    url = "https://api.groq.com/openai/v1/models" if prov == "groq" else "https://openrouter.ai/api/v1/auth/key"
    try:
        resp = httpx.get(url, headers={"Authorization": f"Bearer {api_key}"}, timeout=10.0)
        if resp.status_code == 200:
            return {"ok": True, "provider": prov, "key_mode": mode, "message": "Connection verified."}
        if resp.status_code in (401, 403):
            return {"ok": False, "provider": prov, "key_mode": mode, "message": "Invalid or unauthorized API key."}
        return {"ok": False, "provider": prov, "key_mode": mode, "message": f"Provider returned HTTP {resp.status_code}."}
    except httpx.HTTPError as exc:
        return {"ok": False, "provider": prov, "key_mode": mode, "message": f"Connection failed: {str(exc)}"}


# Multi-Turn Conversational Copilot Chat Endpoint
@router.post("/chat", response_model=AgentChatResponse)
def chat_with_agent(
    request: AgentChatRequest,
    x_provider_api_key: Optional[str] = Header(None, alias="X-Provider-API-Key"),
    x_key_mode: Optional[str] = Header(None, alias="X-Key-Mode"),
    workflow: AgentWorkflowEngine = Depends(get_agent_workflow)
):
    """Interact with PetroNARM Agent with multi-turn conversation, tool execution, and optional BYOK."""
    max_chars = int(os.getenv("MAX_MESSAGE_CHARS", "4000"))
    if len(request.message or "") > max_chars:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Message exceeds maximum allowed length ({max_chars} characters).",
        )
    try:
        with use_request_provider_credentials(api_key=x_provider_api_key, key_mode=x_key_mode):
            response = workflow.chat(request)
        return response
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"PetroNARM Agent reasoning error: {str(e)}"
        )


# List Conversation Sessions
@router.get("/conversations", response_model=List[ConversationSummary])
def list_conversations(
    limit: int = 20,
    x_user_id: Optional[str] = Header(None, alias="X-User-ID"),
    repo: InMemoryConversationRepository = Depends(get_conversation_repository)
):
    """List recent conversation sessions for the current operator."""
    sessions = repo.list_all(limit=limit)
    if x_user_id and x_user_id != "admin":
        sessions = [s for s in sessions if s.user_id == x_user_id]

    summaries = []
    for s in sessions:
        last_preview = s.messages[-1].content[:80] + "..." if s.messages else None
        summaries.append(ConversationSummary(
            conversation_id=s.conversation_id,
            active_sample_id=s.active_sample_id or "PW-001",
            target_end_use=s.target_end_use,
            message_count=len(s.messages),
            created_at=s.created_at,
            updated_at=s.updated_at,
            last_message_preview=last_preview
        ))
    return summaries


# Get Specific Conversation History (with RBAC ownership enforcement)
@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation_details(
    conversation_id: str,
    x_user_id: Optional[str] = Header(None, alias="X-User-ID"),
    repo: InMemoryConversationRepository = Depends(get_conversation_repository)
):
    """Retrieve full conversation message history and tool events for a session."""
    session = repo.get_by_id(conversation_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation session '{conversation_id}' not found."
        )

    # RBAC Enforcement: verify operator identity
    if x_user_id and session.user_id and x_user_id != session.user_id and x_user_id != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: You do not have authorization to view this conversation session."
        )

    messages = []
    for m in session.messages:
        tool_events = [
            ToolEventSchema(
                tool_name=t.get("tool_name", "tool"),
                status=t.get("status", "completed"),
                message=t.get("message", ""),
                timestamp=t.get("timestamp", ""),
                details=t.get("details", {})
            )
            for t in m.tool_events
        ]
        messages.append(AgentChatMessageSchema(
            role=m.role,
            content=m.content,
            timestamp=m.timestamp,
            tool_events=tool_events
        ))

    return ConversationDetailResponse(
        conversation_id=session.conversation_id,
        user_id=session.user_id,
        active_sample_id=session.active_sample_id or "PW-001",
        target_end_use=session.target_end_use,
        created_at=session.created_at,
        updated_at=session.updated_at,
        messages=messages
    )


# Delete Conversation Session (with RBAC ownership enforcement)
@router.delete("/conversations/{conversation_id}")
def delete_conversation_session(
    conversation_id: str,
    x_user_id: Optional[str] = Header(None, alias="X-User-ID"),
    repo: InMemoryConversationRepository = Depends(get_conversation_repository)
):
    """Clear and delete an active conversation session."""
    session = repo.get_by_id(conversation_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation session '{conversation_id}' not found."
        )

    if x_user_id and session.user_id and x_user_id != session.user_id and x_user_id != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: You do not have authorization to delete this conversation session."
        )

    repo.delete(conversation_id)
    return {"status": "success", "deleted_conversation_id": conversation_id}


# Secure Report Download Endpoint
@router.get("/reports/{report_id}/download")
def download_engineering_report(
    report_id: str,
    x_user_id: Optional[str] = Header(None, alias="X-User-ID"),
    repo: InMemoryReportRepository = Depends(get_report_repository)
):
    """Securely download a compiled PDF engineering report."""
    report = repo.get_by_id(report_id)
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Engineering report '{report_id}' not found."
        )

    if x_user_id and report.operator_id != x_user_id and x_user_id != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: You do not have permission to download this engineering report."
        )

    if not os.path.exists(report.file_path):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report PDF file not found on storage disk."
        )

    return FileResponse(
        path=report.file_path,
        filename=os.path.basename(report.file_path),
        media_type="application/pdf"
    )


# List Operator Reports
@router.get("/reports", response_model=List[ReportMetadata])
def list_operator_reports(
    limit: int = 50,
    x_user_id: Optional[str] = Header(None, alias="X-User-ID"),
    repo: InMemoryReportRepository = Depends(get_report_repository)
):
    """List recent engineering reports for the authenticated operator."""
    if x_user_id and x_user_id != "admin":
        return repo.list_by_operator(x_user_id, limit=limit)
    return repo.list_all(limit=limit)


# Model Integration Registry Status
@router.get("/registry/status")
def get_registry_status(
    registry: ServiceRegistry = Depends(get_service_registry)
):
    """Inspect current model integration slots and DEMO vs REAL configuration status."""
    return registry.get_status()


# Switch Execution Mode (DEMO vs REAL)
@router.post("/registry/mode")
def set_registry_mode(
    mode: str,
    registry: ServiceRegistry = Depends(get_service_registry)
):
    """Switch execution mode between 'DEMO' and 'REAL'."""
    try:
        exec_mode = ExecutionMode(mode.upper())
        registry.set_mode(exec_mode)
        return {"status": "success", "mode": exec_mode.value}
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid mode. Must be 'DEMO' or 'REAL'."
        )


# Legacy Single-Query Endpoint (Preserved for backwards compatibility with tests)
@router.post("/query", response_model=AgentQueryResponse)
def query_agent(
    request: AgentQueryRequest,
    workflow: AgentWorkflowEngine = Depends(get_agent_workflow)
):
    initial_state: AgentState = {
        "user_query": request.question,
        "sample_id": request.sample_id,
        "allow_context_sample_fallback": True,
        "target_end_use": request.target_end_use or "subsurface_reinjection",
        "warnings": [],
        "errors": [],
        "provenance": {"is_synthetic": True, "adapters_used": []}
    }

    result = workflow.run(initial_state)

    if result.get("errors"):
        for err in result["errors"]:
            if "not found in repository" in err:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=err)

    details = {}
    if result.get("risk_result"):
        details["risk"] = result["risk_result"].model_dump()
    if result.get("selected_route"):
        details["recommended_route"] = result["selected_route"].model_dump()
    if result.get("cost_result"):
        details["cost"] = result["cost_result"].model_dump()
    if result.get("shap_result"):
        details["explainability"] = result["shap_result"].model_dump()

    legacy_intent = result.get("intent", "full_advisory")
    if legacy_intent == "sample_analysis":
        legacy_intent = "data_query"

    return AgentQueryResponse(
        request_id=result.get("request_id", "REQ-UNKNOWN"),
        intent=legacy_intent,
        summary=result.get("final_response", "Workflow execution completed."),
        decision_record_id=result.get("decision_record_id"),
        approval_required=result.get("approval_required", True),
        details=details,
        warnings=result.get("warnings", []),
        provenance=result.get("provenance", {"is_synthetic": True})
    )
