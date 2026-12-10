from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from app.schemas.water import ProvenanceType


class ReportType(str, Enum):
    COMPLETE_ASSESSMENT = "COMPLETE_ASSESSMENT"
    WATER_QUALITY = "WATER_QUALITY"
    RISK_AND_SHAP = "RISK_AND_SHAP"
    MODULE_EVALUATION = "MODULE_EVALUATION"
    ROUTE_COMPARISON = "ROUTE_COMPARISON"
    ECONOMIC_ANALYSIS = "ECONOMIC_ANALYSIS"
    DECISION_RECORD = "DECISION_RECORD"


class ReportMetadata(BaseModel):
    report_id: str
    report_type: ReportType
    title: str
    sample_id: str
    operator_id: str = "engineer_operator"
    conversation_id: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    file_path: str
    file_size_bytes: int = 0
    page_count: int = 1
    provenance: ProvenanceType = ProvenanceType.DEMO_SYNTHETIC
    execution_mode: str = "DEMO"
    is_valid: bool = True
    sections_included: List[str] = Field(default_factory=list)


class ReportGenerationRequest(BaseModel):
    sample_id: str
    report_type: ReportType = ReportType.COMPLETE_ASSESSMENT
    target_end_use: Optional[str] = "subsurface_reinjection"
    operator_id: Optional[str] = "engineer_operator"
    conversation_id: Optional[str] = None
    custom_title: Optional[str] = None
    include_shap: bool = True
    include_economics: bool = True


class ReportGenerationResult(BaseModel):
    report_id: str
    report_type: ReportType
    title: str
    sample_id: str
    download_url: str
    file_name: str
    file_size_bytes: int
    page_count: int
    sections_included: List[str]
    created_at: str
    provenance: ProvenanceType = ProvenanceType.DEMO_SYNTHETIC
    execution_mode: str = "DEMO"
    summary_snippet: str

