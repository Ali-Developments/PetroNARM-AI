from typing import List, Optional, Protocol, runtime_checkable
from app.schemas.water import WaterSample
from app.schemas.decision import DecisionRecord, ApprovalRecord


@runtime_checkable
class SampleRepository(Protocol):
    def get_by_id(self, sample_id: str) -> Optional[WaterSample]:
        ...

    def save(self, sample: WaterSample) -> WaterSample:
        ...

    def list_all(self, limit: int = 50) -> List[WaterSample]:
        ...


@runtime_checkable
class DecisionRepository(Protocol):
    def get_by_id(self, decision_id: str) -> Optional[DecisionRecord]:
        ...

    def save(self, decision: DecisionRecord) -> DecisionRecord:
        ...

    def list_all(self, limit: int = 50) -> List[DecisionRecord]:
        ...


@runtime_checkable
class ApprovalRepository(Protocol):
    def get_by_id(self, approval_id: str) -> Optional[ApprovalRecord]:
        ...

    def save(self, approval: ApprovalRecord) -> ApprovalRecord:
        ...
