from typing import List, Optional, Protocol, runtime_checkable
from app.schemas.water import WaterSample, WaterQuality, ValidationResult
from app.schemas.risk import RiskPrediction
from app.schemas.module import ModulePrediction, OperatingConditions
from app.schemas.route import RouteSearchResponse, TreatmentRoute
from app.schemas.cost import RouteEconomics
from app.schemas.explain import SHAPExplanation
from app.schemas.hardware import ActuationCommand, ActuationResult, HardwareTelemetry


@runtime_checkable
class ValidationService(Protocol):
    def validate_sample(self, sample: WaterSample) -> ValidationResult:
        """Validate sample quality, physical bounds, and missing values."""
        ...


@runtime_checkable
class RiskService(Protocol):
    def predict_risk(self, sample: WaterSample) -> RiskPrediction:
        """Predict water scaling, fouling, and souring risk scores."""
        ...


@runtime_checkable
class TreatmentModuleService(Protocol):
    def predict_module_output(
        self,
        module_name: str,
        inlet: WaterQuality,
        conditions: OperatingConditions
    ) -> ModulePrediction:
        """Predict outlet water quality and unit resource consumption."""
        ...


@runtime_checkable
class RecommendationService(Protocol):
    def search_valid_routes(
        self,
        sample: WaterSample,
        target_end_use: str
    ) -> RouteSearchResponse:
        """Search and rank candidate treatment trains against end-use constraints."""
        ...


@runtime_checkable
class CostService(Protocol):
    def estimate_route_cost(
        self,
        route: TreatmentRoute,
        inlet: WaterQuality,
        flow_rate_m3_day: float = 500.0
    ) -> RouteEconomics:
        """Estimate technical CAPEX/OPEX and economic savings against disposal."""
        ...


@runtime_checkable
class ExplainabilityService(Protocol):
    def get_risk_explanation(self, sample: WaterSample) -> SHAPExplanation:
        """Generate SHAP local feature attributions for ML risk predictions."""
        ...


@runtime_checkable
class SensorService(Protocol):
    def get_current_reading(self) -> WaterSample:
        """Fetch current telemetry from side-stream physical or simulated sensor cell."""
        ...


@runtime_checkable
class HardwareService(Protocol):
    def execute_treatment_route(self, command: ActuationCommand) -> ActuationResult:
        """Dispatch actuation commands to the treatment hardware after verified approval."""
        ...

    def get_telemetry(self) -> HardwareTelemetry:
        """Get current live hardware status, pressure, valve and pump states."""
        ...
