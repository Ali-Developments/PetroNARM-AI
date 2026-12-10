from typing import Any, Dict, Optional
from app.domain.exceptions import ModelNotConfiguredException
from app.domain.interfaces import (
    CostService,
    ExplainabilityService,
    RecommendationService,
    RiskService,
    TreatmentModuleService,
)
from app.schemas.water import ExecutionMode, ProvenanceType


class ServiceRegistry:
    """Centralized Ports-and-Adapters Model Registry.
    
    Provides strict isolation between DEMO (synthetic simulation) and REAL (future team models)
    modes. When in REAL mode, unconfigured model slots return a clear NOT_CONFIGURED status and
    NEVER silently fall back to DEMO adapters.
    """

    SLOT_METADATA = {
        "risk": {"team": "Rana & Hesham", "target": "Risk Prediction Model"},
        "module": {"team": "Ahmed & Aya", "target": "Treatment Module Simulation"},
        "recommendation": {"team": "Nada & Rana", "target": "Route Optimization Engine"},
        "explainability": {"team": "Ali & Roya", "target": "SHAP Explainability Model"},
        "cost": {"team": "Ali & Roya", "target": "Economic Cost Analysis"},
    }

    def __init__(self, mode: ExecutionMode = ExecutionMode.DEMO):
        self._mode = mode
        self._demo_adapters: Dict[str, Any] = {}
        self._real_adapters: Dict[str, Any] = {}

    @property
    def mode(self) -> ExecutionMode:
        return self._mode

    def set_mode(self, mode: ExecutionMode):
        self._mode = mode

    def register_demo_adapter(self, slot: str, adapter: Any):
        self._demo_adapters[slot] = adapter

    def register_real_adapter(self, slot: str, adapter: Any):
        self._real_adapters[slot] = adapter

    def is_slot_configured(self, slot: str, mode: Optional[ExecutionMode] = None) -> bool:
        check_mode = mode or self._mode
        if check_mode == ExecutionMode.DEMO:
            return slot in self._demo_adapters
        return slot in self._real_adapters

    def get_service(self, slot: str, mode: Optional[ExecutionMode] = None) -> Any:
        active_mode = mode or self._mode
        if active_mode == ExecutionMode.DEMO:
            adapter = self._demo_adapters.get(slot)
            if not adapter:
                meta = self.SLOT_METADATA.get(slot, {"team": "Unknown"})
                raise ModelNotConfiguredException(slot, meta["team"], f"DEMO simulation adapter for '{slot}' is missing.")
            return adapter

        # REAL mode: Strict check. Never silently fall back.
        real_adapter = self._real_adapters.get(slot)
        if not real_adapter:
            meta = self.SLOT_METADATA.get(slot, {"team": "Unknown"})
            raise ModelNotConfiguredException(
                slot_name=slot,
                team=meta["team"],
                message=f"Real model for '{slot}' (Team: {meta['team']}) is NOT_CONFIGURED. Please deploy model weights or switch to DEMO mode."
            )
        return real_adapter

    def get_risk_service(self, mode: Optional[ExecutionMode] = None) -> RiskService:
        return self.get_service("risk", mode)

    def get_module_service(self, mode: Optional[ExecutionMode] = None) -> TreatmentModuleService:
        return self.get_service("module", mode)

    def get_recommendation_service(self, mode: Optional[ExecutionMode] = None) -> RecommendationService:
        return self.get_service("recommendation", mode)

    def get_explainability_service(self, mode: Optional[ExecutionMode] = None) -> ExplainabilityService:
        return self.get_service("explainability", mode)

    def get_cost_service(self, mode: Optional[ExecutionMode] = None) -> CostService:
        return self.get_service("cost", mode)

    def get_status(self) -> Dict[str, Any]:
        slots_status = {}
        for slot, meta in self.SLOT_METADATA.items():
            slots_status[slot] = {
                "team": meta["team"],
                "target": meta["target"],
                "demo_available": slot in self._demo_adapters,
                "real_configured": slot in self._real_adapters,
                "active_adapter": (
                    "REAL_MODEL_OUTPUT" if (self._mode == ExecutionMode.REAL and slot in self._real_adapters)
                    else ("DEMO_SYNTHETIC" if self._mode == ExecutionMode.DEMO else "NOT_CONFIGURED")
                )
            }
        return {
            "current_mode": self._mode.value,
            "slots": slots_status,
            "can_execute_real": all(slot in self._real_adapters for slot in self.SLOT_METADATA),
        }

