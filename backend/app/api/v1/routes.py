from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from typing import Optional
from app.api.deps import get_recommendation_service, get_sample_repository
from app.domain.interfaces import RecommendationService
from app.repositories.interfaces import SampleRepository
from app.schemas.route import RouteSearchResponse
from app.schemas.water import WaterSample

router = APIRouter(prefix="/routes", tags=["Route Recommendation"])


class RouteEvaluationRequest(BaseModel):
    sample_id: Optional[str] = None
    sample: Optional[WaterSample] = None
    target_end_use: str = "subsurface_reinjection"


@router.post("/evaluate", response_model=RouteSearchResponse)
def evaluate_routes(
    request: RouteEvaluationRequest,
    rec_svc: RecommendationService = Depends(get_recommendation_service),
    sample_repo: SampleRepository = Depends(get_sample_repository)
):
    target_sample = request.sample
    if not target_sample and request.sample_id:
        target_sample = sample_repo.get_by_id(request.sample_id)
        if not target_sample:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Sample '{request.sample_id}' not found."
            )

    if not target_sample:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either 'sample_id' or inline 'sample' must be provided."
        )

    return rec_svc.search_valid_routes(
        sample=target_sample,
        target_end_use=request.target_end_use
    )
