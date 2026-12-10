from fastapi import APIRouter, Depends, HTTPException, status
from app.api.deps import get_approval_service
from app.domain.exceptions import DecisionNotFoundException
from app.schemas.decision import ApprovalRecord, ApprovalRequest
from app.services.approval_service import ApprovalService

router = APIRouter(prefix="/approvals", tags=["Human Approvals & Safety"])


@router.post("", response_model=ApprovalRecord)
def submit_approval(
    request: ApprovalRequest,
    approval_svc: ApprovalService = Depends(get_approval_service)
):
    try:
        return approval_svc.process_approval(request)
    except DecisionNotFoundException as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )


@router.get("/{approval_id}", response_model=ApprovalRecord)
def get_approval(
    approval_id: str,
    approval_svc: ApprovalService = Depends(get_approval_service)
):
    record = approval_svc.get_approval(approval_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Approval record '{approval_id}' not found."
        )
    return record
