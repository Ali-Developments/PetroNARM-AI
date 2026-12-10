from fastapi import APIRouter, Depends
from pydantic import BaseModel
from app.api.deps import get_module_service
from app.domain.interfaces import TreatmentModuleService
from app.schemas.module import ModulePrediction, OperatingConditions
from app.schemas.water import WaterQuality

router = APIRouter(prefix="/modules", tags=["Treatment Modules"])


class ModuleEvaluationRequest(BaseModel):
    module_name: str
    inlet_quality: WaterQuality
    operating_conditions: OperatingConditions


@router.post("/evaluate", response_model=ModulePrediction)
def evaluate_module(
    request: ModuleEvaluationRequest,
    module_svc: TreatmentModuleService = Depends(get_module_service)
):
    return module_svc.predict_module_output(
        module_name=request.module_name,
        inlet=request.inlet_quality,
        conditions=request.operating_conditions
    )
