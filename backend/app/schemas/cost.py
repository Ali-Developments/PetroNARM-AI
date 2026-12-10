from typing import Any, Dict, Optional
from pydantic import BaseModel, Field, model_validator
from app.schemas.water import ProvenanceType


class CostBreakdown(BaseModel):
    energy_cost: Optional[float] = None
    chemical_cost: Optional[float] = None
    maintenance_cost: Optional[float] = None
    media_replacement_cost: Optional[float] = None
    capex_amortized: Optional[float] = None
    transport_cost: Optional[float] = None
    disposal_cost: Optional[float] = None
    reinjection_cost: Optional[float] = None
    total_treatment_cost: Optional[float] = None
    unit: str = "USD/m3"


class CostDistribution(BaseModel):
    p10: Optional[float] = None
    p50: Optional[float] = None
    p90: Optional[float] = None
    unit: str = "USD/m3"


class EconomicComparison(BaseModel):
    baseline_disposal_cost_usd_m3: Optional[float] = None
    net_saving_usd_m3: Optional[float] = None
    saving_percent: Optional[float] = None
    daily_savings_usd: Optional[float] = None
    freshwater_replacement_credit_usd_m3: Optional[float] = None


class RouteEconomics(BaseModel):
    route_id: str
    cost_breakdown: CostBreakdown = Field(default_factory=CostBreakdown)
    distribution: CostDistribution = Field(default_factory=CostDistribution)
    economic_comparison: EconomicComparison = Field(default_factory=EconomicComparison)
    capex_usd: Optional[float] = None
    opex_usd_per_m3: Optional[float] = None
    assumptions: Dict[str, Any] = Field(default_factory=dict)
    cost_model_version: str = "mock-v1"
    confidence: float = 1.0
    model_version: str = "mock-v1"
    is_synthetic: bool = True
    provenance: ProvenanceType = ProvenanceType.MOCK_ADAPTER

    @model_validator(mode="after")
    def sync_cost_fields(self):
        if self.opex_usd_per_m3 is None and self.cost_breakdown.total_treatment_cost is not None:
            self.opex_usd_per_m3 = self.cost_breakdown.total_treatment_cost
        if not self.cost_model_version and self.model_version:
            self.cost_model_version = self.model_version
        return self
