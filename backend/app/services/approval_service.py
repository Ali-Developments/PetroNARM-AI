import uuid
from datetime import datetime, timezone
from typing import Optional
from app.domain.exceptions import DecisionNotFoundException
from app.repositories.interfaces import ApprovalRepository, DecisionRepository
from app.schemas.decision import ApprovalRecord, ApprovalRequest, ApprovalStatus


class ApprovalService:
    """Manages human engineer approval lifecycle and hardware actuation authorization."""

    def __init__(self, approval_repo: ApprovalRepository, decision_repo: DecisionRepository):
        self.approval_repo = approval_repo
        self.decision_repo = decision_repo

    def process_approval(self, request: ApprovalRequest) -> ApprovalRecord:
        decision = self.decision_repo.get_by_id(request.decision_id)
        if not decision:
            raise DecisionNotFoundException(f"Decision record '{request.decision_id}' not found.")

        is_approved = request.action.lower() == "approve"
        status = ApprovalStatus.APPROVED if is_approved else ApprovalStatus.REJECTED

        approval_id = f"APPR-{uuid.uuid4().hex[:8].upper()}"
        record = ApprovalRecord(
            approval_id=approval_id,
            decision_id=request.decision_id,
            engineer_id=request.engineer_id,
            status=status,
            approved_at=datetime.now(timezone.utc),
            comments=request.comments,
            hardware_execution_authorized=is_approved
        )

        # Update decision status
        decision.approval_status = status
        self.decision_repo.save(decision)
        self.approval_repo.save(record)

        return record

    def get_approval(self, approval_id: str) -> Optional[ApprovalRecord]:
        return self.approval_repo.get_by_id(approval_id)
