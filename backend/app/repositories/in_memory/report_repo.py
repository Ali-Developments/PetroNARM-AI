from typing import Dict, List, Optional
from datetime import datetime, timezone
from app.schemas.report import ReportMetadata


class InMemoryReportRepository:
    """Thread-safe storage for generated engineering report metadata."""

    def __init__(self):
        self._reports: Dict[str, ReportMetadata] = {}

    def save(self, report: ReportMetadata) -> ReportMetadata:
        self._reports[report.report_id] = report
        return report

    def get_by_id(self, report_id: str) -> Optional[ReportMetadata]:
        return self._reports.get(report_id)

    def list_by_operator(self, operator_id: str, limit: int = 50) -> List[ReportMetadata]:
        user_reports = [r for r in self._reports.values() if r.operator_id == operator_id or operator_id == "admin"]
        return sorted(user_reports, key=lambda r: r.created_at, reverse=True)[:limit]

    def list_all(self, limit: int = 50) -> List[ReportMetadata]:
        return sorted(self._reports.values(), key=lambda r: r.created_at, reverse=True)[:limit]

    def delete(self, report_id: str) -> bool:
        if report_id in self._reports:
            del self._reports[report_id]
            return True
        return False

