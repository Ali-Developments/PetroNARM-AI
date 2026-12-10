from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, model_validator
from app.schemas.water import ProvenanceType


class FeatureContribution(BaseModel):
    feature_name: str
    feature_value: Optional[float] = None
    shap_value: float
    direction: str  # "increases_risk" or "decreases_risk"
    attribution_direction: Optional[str] = None

    @model_validator(mode="after")
    def sync_direction(self):
        if not self.attribution_direction:
            self.attribution_direction = self.direction
        return self


class SHAPExplanation(BaseModel):
    sample_id: str
    base_risk_score: float
    predicted_risk_score: float
    base_value: Optional[float] = None
    feature_names: List[str] = Field(default_factory=list)
    top_features: List[FeatureContribution] = Field(default_factory=list)
    feature_attributions: List[FeatureContribution] = Field(default_factory=list)
    explanation_metadata: Dict[str, Any] = Field(default_factory=dict)
    model_version: str = "mock-v1"
    is_synthetic: bool = True
    provenance: ProvenanceType = ProvenanceType.MOCK_ADAPTER

    @model_validator(mode="after")
    def sync_shap_fields(self):
        if self.base_value is None:
            self.base_value = self.base_risk_score
        if not self.feature_attributions and self.top_features:
            self.feature_attributions = list(self.top_features)
        if not self.top_features and self.feature_attributions:
            self.top_features = list(self.feature_attributions)
        if not self.feature_names and self.top_features:
            self.feature_names = [f.feature_name for f in self.top_features]
        return self
