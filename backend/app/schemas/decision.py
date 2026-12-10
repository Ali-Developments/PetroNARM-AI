from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from app.schemas.cost import CostDistribution
from app.schemas.explain import FeatureContribution
from app.schemas.risk import RiskPrediction
from app.schemas.route import TreatmentRoute
from app.schemas.water import WaterQuality


class ApprovalStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class DecisionRecord(BaseModel):
    decision_id: str
    sample_id: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    risk: Optional[RiskPrediction] = None
    recommended_route: Optional[TreatmentRoute] = None
    expected_quality: Optional[WaterQuality] = None
    cost: Optional[CostDistribution] = None
    binding_constraints: List[str] = Field(default_factory=list)
    explainability: Dict[str, Any] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)
    approval_required: bool = True
    approval_status: ApprovalStatus = ApprovalStatus.PENDING
    versions: Dict[str, str] = Field(default_factory=dict)


class ApprovalRequest(BaseModel):
    decision_id: str
    engineer_id: str
    action: str = "approve"  # "approve" or "reject"
    comments: Optional[str] = None
    signature_token: Optional[str] = None


class ApprovalRecord(BaseModel):
    approval_id: str
    decision_id: str
    engineer_id: str
    status: ApprovalStatus
    approved_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    comments: Optional[str] = None
    hardware_execution_authorized: bool = False
