from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from typing import Optional
from app.api.deps import get_explainability_service, get_sample_repository
from app.domain.interfaces import ExplainabilityService
from app.repositories.interfaces import SampleRepository
from app.schemas.explain import SHAPExplanation
from app.schemas.water import WaterSample

router = APIRouter(prefix="/explain", tags=["Explainability"])


class ExplainRiskRequest(BaseModel):
    sample_id: Optional[str] = None
    sample: Optional[WaterSample] = None


@router.post("/risk", response_model=SHAPExplanation)
def explain_risk(
    request: ExplainRiskRequest,
    explain_svc: ExplainabilityService = Depends(get_explainability_service),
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

    return explain_svc.get_risk_explanation(target_sample)
