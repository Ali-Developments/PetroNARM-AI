from typing import List, Optional
from pydantic import BaseModel, Field, model_validator
from app.schemas.water import WaterQuality, ProvenanceType


class TreatmentRoute(BaseModel):
    route_id: str
    modules: List[str]
    expected_outlet_quality: WaterQuality
    meets_target: Optional[bool] = None  # None if unverified/TBD, True if fully verified, False if failed
    compliance_status: str = "verified"  # "verified", "unverified_tbd", "failed"
    binding_constraints: List[str] = Field(default_factory=list)
    estimated_rank: Optional[int] = None
    recommendation_rationale: Optional[str] = None
    warnings: List[str] = Field(default_factory=list)


class RejectedRoute(BaseModel):
    route_id: str
    modules: List[str]
    rejection_reason: str
    failed_constraints: List[str] = Field(default_factory=list)


class RouteSearchResponse(BaseModel):
    target_end_use: str
    valid_routes: List[TreatmentRoute] = Field(default_factory=list)
    candidate_routes: List[TreatmentRoute] = Field(default_factory=list)
    feasible_routes: List[TreatmentRoute] = Field(default_factory=list)
    rejected_routes: List[RejectedRoute] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    model_version: str = "mock-v1"
    is_synthetic: bool = True
    provenance: ProvenanceType = ProvenanceType.ENGINEERING_RULE

    @model_validator(mode="after")
    def sync_route_aliases(self):
        if self.valid_routes and not self.feasible_routes:
            self.feasible_routes = list(self.valid_routes)
        if self.valid_routes and not self.candidate_routes:
            self.candidate_routes = list(self.valid_routes)
        return self
