from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ActuationCommand(BaseModel):
    approval_id: str
    decision_id: str
    route_id: str
    target_flow_rate_l_min: Optional[float] = 1.8
    emergency_stop: bool = False


class HardwareTelemetry(BaseModel):
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    is_connected: bool = True
    active_route_id: Optional[str] = None
    flow_rate_l_min: float = 0.0
    system_pressure_bar: float = 0.0
    temperature_c: float = 25.0
    interlocks_normal: bool = True
    valve_states: Dict[str, bool] = Field(default_factory=dict)
    pump_states: Dict[str, bool] = Field(default_factory=dict)
    firmware_version: str = "esp32-mock-v1"


class ActuationResult(BaseModel):
    execution_id: str
    status: str  # "RUNNING", "FAILED", "ABORTED"
    active_route: str
    modules_engaged: List[str] = Field(default_factory=list)
    telemetry: HardwareTelemetry
    executed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    is_synthetic: bool = True
