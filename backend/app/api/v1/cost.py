from fastapi import APIRouter, Depends
from pydantic import BaseModel
from typing import List, Optional
from app.api.deps import get_cost_service
from app.domain.interfaces import CostService
from app.schemas.cost import RouteEconomics
from app.schemas.route import TreatmentRoute
from app.schemas.water import WaterQuality

router = APIRouter(prefix="/cost", tags=["Cost Estimation"])


class CostEstimationRequest(BaseModel):
    route_id: str
    modules: Optional[List[str]] = None
    inlet_quality: Optional[WaterQuality] = None
    flow_rate_m3_day: float = 500.0
    inlet_tds_mg_l: Optional[float] = None


@router.post("/estimate", response_model=RouteEconomics)
def estimate_cost(
    request: CostEstimationRequest,
    cost_svc: CostService = Depends(get_cost_service)
):
    # Route module mapping fallback for backward compatibility
    route_modules = request.modules
    if not route_modules:
        default_route_trains = {
            "R-01": ["flotation"],
            "R-02": ["flotation", "media_filtration"],
            "R-03": ["hydrocyclone", "media_filtration"],
            "R-04": ["flotation", "media_filtration", "desalination"],
        }
        route_modules = default_route_trains.get(request.route_id, ["flotation", "media_filtration"])

    inlet = request.inlet_quality or WaterQuality()
    if request.inlet_tds_mg_l is not None and inlet.tds_mg_l is None:
        inlet.tds_mg_l = request.inlet_tds_mg_l

    dummy_route = TreatmentRoute(
        route_id=request.route_id,
        modules=route_modules,
        expected_outlet_quality=inlet
    )
    return cost_svc.estimate_route_cost(
        route=dummy_route,
        inlet=inlet,
        flow_rate_m3_day=request.flow_rate_m3_day
    )
