from typing import Dict, List, Optional
from app.schemas.decision import DecisionRecord, ApprovalRecord


class InMemoryDecisionRepository:
    def __init__(self):
        self._decisions: Dict[str, DecisionRecord] = {}

    def get_by_id(self, decision_id: str) -> Optional[DecisionRecord]:
        return self._decisions.get(decision_id)

    def save(self, decision: DecisionRecord) -> DecisionRecord:
        self._decisions[decision.decision_id] = decision
        return decision

    def list_all(self, limit: int = 50) -> List[DecisionRecord]:
        return list(self._decisions.values())[:limit]


class InMemoryApprovalRepository:
    def __init__(self):
        self._approvals: Dict[str, ApprovalRecord] = {}

    def get_by_id(self, approval_id: str) -> Optional[ApprovalRecord]:
        return self._approvals.get(approval_id)

    def save(self, approval: ApprovalRecord) -> ApprovalRecord:
        self._approvals[approval.approval_id] = approval
        return approval
