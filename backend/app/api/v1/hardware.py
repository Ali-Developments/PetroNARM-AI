from fastapi import APIRouter, Depends, HTTPException, status
from app.api.deps import get_hardware_service
from app.domain.exceptions import SafetyInterlockTrippedException, UnauthorizedActuationException
from app.domain.interfaces import HardwareService
from app.schemas.hardware import ActuationCommand, ActuationResult, HardwareTelemetry

router = APIRouter(prefix="/hardware", tags=["Hardware & Actuation"])


@router.post("/execute", response_model=ActuationResult)
def execute_hardware_actuation(
    command: ActuationCommand,
    hw_svc: HardwareService = Depends(get_hardware_service)
):
    try:
        return hw_svc.execute_treatment_route(command)
    except UnauthorizedActuationException as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e)
        )
    except SafetyInterlockTrippedException as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e)
        )


@router.get("/telemetry", response_model=HardwareTelemetry)
def get_hardware_telemetry(
    hw_svc: HardwareService = Depends(get_hardware_service)
):
    return hw_svc.get_telemetry()
