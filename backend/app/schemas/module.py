from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from app.schemas.water import WaterQuality, ProvenanceType


class OperatingConditions(BaseModel):
    flow_rate_l_min: Optional[float] = None
    pressure_bar: Optional[float] = None
    temperature_c: Optional[float] = None
    chemical_dosing_rate_mg_l: Optional[float] = None
    extra_params: Dict[str, Any] = Field(default_factory=dict)


class ModulePrediction(BaseModel):
    module_name: str
    predicted_outlet_quality: WaterQuality
    efficiency: Dict[str, float] = Field(default_factory=dict)
    removal_efficiency: Dict[str, float] = Field(default_factory=dict)
    operating_constraints: Dict[str, Any] = Field(default_factory=dict)
    uncertainty: Dict[str, float] = Field(default_factory=dict)
    energy_estimate_kwh_m3: Optional[float] = None
    chemical_estimate_mg_l: Optional[float] = None
    warnings: List[str] = Field(default_factory=list)
    model_version: str = "mock-v1"
    is_synthetic: bool = True
    provenance: ProvenanceType = ProvenanceType.MOCK_ADAPTER
