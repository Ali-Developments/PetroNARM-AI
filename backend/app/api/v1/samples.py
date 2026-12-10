from fastapi import APIRouter, Depends, HTTPException, status
from app.api.deps import get_sample_repository, get_validation_service
from app.domain.interfaces import ValidationService
from app.repositories.interfaces import SampleRepository
from app.schemas.water import WaterSample

router = APIRouter(prefix="/samples", tags=["Water Samples"])


@router.post("", status_code=status.HTTP_201_CREATED)
def ingest_sample(
    sample: WaterSample,
    repo: SampleRepository = Depends(get_sample_repository),
    validator: ValidationService = Depends(get_validation_service)
):
    val = validator.validate_sample(sample)
    sample.quality_flag = val.quality_flag
    repo.save(sample)
    return {
        "sample_id": sample.sample_id,
        "quality_flag": sample.quality_flag.value,
        "is_valid_for_inference": val.is_valid_for_inference,
        "warnings": val.warnings,
        "errors": val.errors
    }


@router.get("/{sample_id}", response_model=WaterSample)
def get_sample(
    sample_id: str,
    repo: SampleRepository = Depends(get_sample_repository)
):
    sample = repo.get_by_id(sample_id)
    if not sample:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sample '{sample_id}' not found."
        )
    return sample


@router.get("", response_model=list[WaterSample])
def list_samples(
    limit: int = 50,
    repo: SampleRepository = Depends(get_sample_repository)
):
    return repo.list_all(limit=limit)
