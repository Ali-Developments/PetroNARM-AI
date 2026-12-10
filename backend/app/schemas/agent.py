from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, model_validator


# Legacy single-query schemas (Preserved for backwards compatibility with test suites)
class AgentQueryRequest(BaseModel):
    sample_id: str
    question: str
    target_end_use: Optional[str] = "subsurface_reinjection"
    context: Dict[str, Any] = Field(default_factory=dict)


class AgentQueryResponse(BaseModel):
    request_id: str
    intent: str
    summary: str
    decision_record_id: Optional[str] = None
    approval_required: bool = True
    details: Dict[str, Any] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)
    provenance: Dict[str, Any] = Field(default_factory=dict)


# Multi-Turn Conversational Copilot Schemas
class ToolEventSchema(BaseModel):
    tool_name: str
    status: str  # "started", "completed", "failed"
    message: str
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    details: Dict[str, Any] = Field(default_factory=dict)


class AgentChatMessageSchema(BaseModel):
    role: str  # "user", "assistant", "system"
    content: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    tool_events: List[ToolEventSchema] = Field(default_factory=list)


class AgentChatRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None
    sample_id: Optional[str] = "PW-001"
    target_end_use: Optional[str] = "subsurface_reinjection"
    dashboard_context: Optional[Dict[str, Any]] = Field(default_factory=dict)
    user_id: Optional[str] = "engineer_operator"
    execution_mode: Optional[str] = "DEMO"  # "DEMO" or "REAL"
    mode: Optional[str] = None              # Alias for execution_mode if provided in payload
    provider: Optional[str] = None          # "groq", "openrouter", "karnak", "petronarm", "ollama", or "default"
    model: Optional[str] = None             # Optional custom model ID
    copilot_mode: str = "agent"             # "agent" or "direct_llm"

    @model_validator(mode="before")
    @classmethod
    def reconcile_mode_and_provider(cls, data: Any) -> Any:
        if isinstance(data, dict):
            # If 'mode' is provided but not 'execution_mode', reconcile
            if "mode" in data and data["mode"] and not data.get("execution_mode"):
                data["execution_mode"] = data["mode"]
            elif "execution_mode" in data and data["execution_mode"] and not data.get("mode"):
                data["mode"] = data["execution_mode"]
        return data


class AgentChatResponse(BaseModel):
    conversation_id: str
    reply: str
    intent: str
    confidence: float = 0.0
    needs_tools: bool = False
    selected_tools: List[str] = Field(default_factory=list)
    skipped_tools: List[str] = Field(default_factory=list)
    copilot_mode: str = "agent"
    response_source: str = "deterministic"  # "llm" or "deterministic"
    sample_id: str
    target_end_use: str
    execution_mode: str = "DEMO"
    provider: Optional[str] = None
    model: Optional[str] = None
    llm_call_count: int = 0
    llm_metrics: Dict[str, Any] = Field(default_factory=dict)
    run_id: Optional[str] = None
    tool_events: List[ToolEventSchema] = Field(default_factory=list)
    evidence_sources: List[str] = Field(default_factory=list)
    missing_measurements: List[str] = Field(default_factory=list)
    uncertainty_notes: List[str] = Field(default_factory=list)
    approval_required: bool = True
    decision_record_id: Optional[str] = None
    downloadable_report: Optional[Dict[str, Any]] = None
    details: Dict[str, Any] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)
    provenance: Dict[str, Any] = Field(default_factory=dict)


class ConversationSummary(BaseModel):
    conversation_id: str
    active_sample_id: str
    target_end_use: str
    message_count: int
    created_at: datetime
    updated_at: datetime
    last_message_preview: Optional[str] = None


class ConversationDetailResponse(BaseModel):
    conversation_id: str
    user_id: Optional[str]
    active_sample_id: str
    target_end_use: str
    created_at: datetime
    updated_at: datetime
    messages: List[AgentChatMessageSchema] = Field(default_factory=list)
