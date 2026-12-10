from datetime import datetime, timezone
import uuid
from app.domain.exceptions import SafetyInterlockTrippedException, UnauthorizedActuationException
from app.domain.interfaces import HardwareService
from app.repositories.interfaces import ApprovalRepository
from app.schemas.decision import ApprovalStatus
from app.schemas.hardware import ActuationCommand, ActuationResult, HardwareTelemetry


class MockHardwareService:
    """Mock Hardware Service representing Ahmed + Nada's pilot rig and ESP32 controller."""

    def __init__(self, approval_repo: ApprovalRepository, interlocks_ok: bool = True):
        self.approval_repo = approval_repo
        self.interlocks_ok = interlocks_ok
        self._current_telemetry = HardwareTelemetry(
            is_connected=True,
            active_route_id=None,
            flow_rate_l_min=0.0,
            system_pressure_bar=0.0,
            temperature_c=25.0,
            interlocks_normal=interlocks_ok,
            valve_states={"V1": False, "V2": False, "V3": False},
            pump_states={"P1": False, "P2": False},
            firmware_version="esp32-mock-v1"
        )

    def execute_treatment_route(self, command: ActuationCommand) -> ActuationResult:
        # Mandatory Safety Gate Check (ADR-003 & Section 25)
        approval = self.approval_repo.get_by_id(command.approval_id)
        if not approval or approval.status != ApprovalStatus.APPROVED or not approval.hardware_execution_authorized:
            raise UnauthorizedActuationException(
                f"Hardware actuation rejected: Approval '{command.approval_id}' is invalid or unauthorized."
            )

        if approval.decision_id != command.decision_id:
            raise UnauthorizedActuationException(
                f"Hardware actuation rejected: Approval '{command.approval_id}' was issued for decision '{approval.decision_id}', but command specified decision '{command.decision_id}'."
            )

        if not self.interlocks_ok or command.emergency_stop:
            raise SafetyInterlockTrippedException(
                "Hardware actuation aborted: Local emergency stop or safety interlock tripped."
            )

        # Update simulated telemetry
        self._current_telemetry = HardwareTelemetry(
            timestamp=datetime.now(timezone.utc),
            is_connected=True,
            active_route_id=command.route_id,
            flow_rate_l_min=command.target_flow_rate_l_min or 1.8,
            system_pressure_bar=2.4,
            temperature_c=26.5,
            interlocks_normal=True,
            valve_states={"V1": True, "V2": True, "V3": False},
            pump_states={"P1": True, "P2": True},
            firmware_version="esp32-mock-v1"
        )

        return ActuationResult(
            execution_id=f"EXEC-{uuid.uuid4().hex[:8].upper()}",
            status="RUNNING",
            active_route=command.route_id,
            modules_engaged=["flotation", "media_filtration"],
            telemetry=self._current_telemetry,
            executed_at=datetime.now(timezone.utc),
            is_synthetic=True
        )

    def get_telemetry(self) -> HardwareTelemetry:
        return self._current_telemetry
