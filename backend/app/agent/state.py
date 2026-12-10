from typing import Any, Dict, List, Optional, TypedDict
from app.schemas.cost import RouteEconomics
from app.schemas.explain import SHAPExplanation
from app.schemas.module import ModulePrediction
from app.schemas.risk import RiskPrediction
from app.schemas.route import TreatmentRoute
from app.schemas.water import ValidationResult, WaterSample


class ToolExecutionRecord(TypedDict):
    tool_name: str
    status: str  # "started", "completed", "failed"
    message: str
    timestamp: str
    details: Dict[str, Any]


class ChatMessage(TypedDict):
    role: str  # "user", "assistant", "system", "tool"
    content: str
    timestamp: Optional[str]


class AgentState(TypedDict, total=False):
    # Session and context identifiers
    conversation_id: str
    user_id: Optional[str]
    request_id: str
    user_query: str
    conversation_history: List[ChatMessage]
    execution_mode: Optional[str]  # "DEMO" or "REAL"
    requested_provider: Optional[str]
    provider: Optional[str]        # "groq", "openrouter", "karnak", "ollama", or "default"
    model: Optional[str]           # Configured model name
    run_id: Optional[str]          # LangSmith or execution run ID
    llm_invoked: bool
    llm_call_count: int
    llm_metrics: Dict[str, Any]
    response_source: str  # "llm" or "deterministic"
    
    # Active focus and intent
    intent: str
    needs_tools: bool
    required_tools: List[str]
    skipped_tools: List[str]
    planner_confidence: float
    allow_context_sample_fallback: bool
    sample_id: Optional[str]
    target_end_use: str
    active_dashboard_context: Dict[str, Any]
    report_type: Optional[str]
    downloadable_report: Optional[Dict[str, Any]]

    # Retrieved system state and tool outputs
    sample: Optional[WaterSample]
    comparison_sample: Optional[WaterSample]
    validation_result: Optional[ValidationResult]
    risk_result: Optional[RiskPrediction]
    shap_result: Optional[SHAPExplanation]
    module_results: List[ModulePrediction]
    candidate_routes: List[TreatmentRoute]
    valid_routes: List[TreatmentRoute]
    selected_route: Optional[TreatmentRoute]
    cost_result: Optional[RouteEconomics]
    decision_record_id: Optional[str]

    # Tool tracking & evidence
    tool_execution_history: List[ToolExecutionRecord]
    evidence_sources: List[str]
    missing_measurements: List[str]
    uncertainty_notes: List[str]

    # Safety & final answer
    warnings: List[str]
    errors: List[str]
    approval_required: bool
    final_response: Optional[str]
    provenance: Dict[str, Any]
