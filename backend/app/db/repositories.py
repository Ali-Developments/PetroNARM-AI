import json
from datetime import datetime, timezone
from typing import Dict, List, Optional
from sqlalchemy.orm import Session

from app.db.models import (
    ApprovalRecordModel,
    ConversationMessageModel,
    ConversationSessionModel,
    DecisionRecordModel,
    ReportMetadataModel,
    WaterSampleModel,
)
from app.repositories.in_memory.conversation_repo import ConversationMessage, ConversationSession
from app.schemas.cost import CostDistribution
from app.schemas.decision import ApprovalRecord, ApprovalStatus, DecisionRecord
from app.schemas.explain import SHAPExplanation
from app.schemas.report import ReportMetadata, ReportType
from app.schemas.risk import RiskPrediction
from app.schemas.route import TreatmentRoute
from app.schemas.water import (
    OptionalWaterMeasurements,
    ProvenanceType,
    QualityFlag,
    WaterQuality,
    WaterSample,
    WaterSampleMetadata,
)


class SqlAlchemySampleRepository:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    def get_by_id(self, sample_id: str) -> Optional[WaterSample]:
        db: Session = self.session_factory()
        try:
            m = db.query(WaterSampleModel).filter(WaterSampleModel.sample_id == sample_id).first()
            if not m:
                return None
            opt_dict = json.loads(m.optional_measurements_json or "{}")
            meta_dict = json.loads(m.metadata_json or "{}")
            return WaterSample(
                sample_id=m.sample_id,
                timestamp=m.timestamp,
                ph=m.ph,
                temperature_c=m.temperature_c,
                ec_ms_cm=m.ec_ms_cm,
                tds_mg_l=m.tds_mg_l,
                turbidity_ntu=m.turbidity_ntu,
                oil_mg_l=m.oil_mg_l,
                flow_rate_l_min=m.flow_rate_l_min,
                optional_measurements=OptionalWaterMeasurements(**opt_dict),
                source=m.source,
                provenance=ProvenanceType(m.provenance) if m.provenance else ProvenanceType.DEMO_SYNTHETIC,
                scenario_name=m.scenario_name,
                quality_flag=QualityFlag(m.quality_flag) if m.quality_flag else QualityFlag.VALID,
                metadata=WaterSampleMetadata(**meta_dict)
            )
        finally:
            db.close()

    def save(self, sample: WaterSample) -> WaterSample:
        db: Session = self.session_factory()
        try:
            m = db.query(WaterSampleModel).filter(WaterSampleModel.sample_id == sample.sample_id).first()
            if not m:
                m = WaterSampleModel(sample_id=sample.sample_id)
                db.add(m)

            m.timestamp = sample.timestamp
            m.ph = sample.ph
            m.temperature_c = sample.temperature_c
            m.ec_ms_cm = sample.ec_ms_cm
            m.tds_mg_l = sample.tds_mg_l
            m.turbidity_ntu = sample.turbidity_ntu
            m.oil_mg_l = sample.oil_mg_l
            m.flow_rate_l_min = sample.flow_rate_l_min
            m.optional_measurements_json = sample.optional_measurements.model_dump_json() if sample.optional_measurements else "{}"
            m.source = sample.source
            m.provenance = sample.provenance.value if hasattr(sample, 'provenance') else "DEMO_SYNTHETIC"
            m.scenario_name = getattr(sample, 'scenario_name', None)
            m.quality_flag = sample.quality_flag.value
            m.metadata_json = sample.metadata.model_dump_json() if sample.metadata else "{}"

            db.commit()
            return sample
        finally:
            db.close()

    def list_all(self, limit: int = 50) -> List[WaterSample]:
        db: Session = self.session_factory()
        try:
            rows = db.query(WaterSampleModel).order_by(WaterSampleModel.timestamp.desc()).limit(limit).all()
            result = []
            for m in rows:
                opt_dict = json.loads(m.optional_measurements_json or "{}")
                meta_dict = json.loads(m.metadata_json or "{}")
                result.append(WaterSample(
                    sample_id=m.sample_id,
                    timestamp=m.timestamp,
                    ph=m.ph,
                    temperature_c=m.temperature_c,
                    ec_ms_cm=m.ec_ms_cm,
                    tds_mg_l=m.tds_mg_l,
                    turbidity_ntu=m.turbidity_ntu,
                    oil_mg_l=m.oil_mg_l,
                    flow_rate_l_min=m.flow_rate_l_min,
                    optional_measurements=OptionalWaterMeasurements(**opt_dict),
                    source=m.source,
                    provenance=ProvenanceType(m.provenance) if m.provenance else ProvenanceType.DEMO_SYNTHETIC,
                    scenario_name=m.scenario_name,
                    quality_flag=QualityFlag(m.quality_flag) if m.quality_flag else QualityFlag.VALID,
                    metadata=WaterSampleMetadata(**meta_dict)
                ))
            return result
        finally:
            db.close()


class SqlAlchemyConversationRepository:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    def get_by_id(self, conversation_id: str) -> Optional[ConversationSession]:
        db: Session = self.session_factory()
        try:
            m = db.query(ConversationSessionModel).filter(ConversationSessionModel.conversation_id == conversation_id).first()
            if not m:
                return None
            messages = []
            for msg_m in m.messages:
                tool_events = json.loads(msg_m.tool_events_json or "[]")
                messages.append(ConversationMessage(
                    role=msg_m.role,
                    content=msg_m.content,
                    timestamp=msg_m.timestamp,
                    tool_events=tool_events
                ))
            return ConversationSession(
                conversation_id=m.conversation_id,
                user_id=m.user_id,
                active_sample_id=m.active_sample_id,
                target_end_use=m.target_end_use,
                created_at=m.created_at,
                updated_at=m.updated_at,
                messages=messages,
                metadata=json.loads(m.metadata_json or "{}")
            )
        finally:
            db.close()

    def save(self, session: ConversationSession) -> ConversationSession:
        db: Session = self.session_factory()
        try:
            m = db.query(ConversationSessionModel).filter(ConversationSessionModel.conversation_id == session.conversation_id).first()
            if not m:
                m = ConversationSessionModel(conversation_id=session.conversation_id)
                db.add(m)

            m.user_id = session.user_id
            m.active_sample_id = session.active_sample_id
            m.target_end_use = session.target_end_use
            m.updated_at = datetime.now(timezone.utc)
            m.metadata_json = json.dumps(session.metadata or {})

            # Replace messages
            db.query(ConversationMessageModel).filter(ConversationMessageModel.conversation_id == session.conversation_id).delete()
            for msg in session.messages:
                db.add(ConversationMessageModel(
                    conversation_id=session.conversation_id,
                    role=msg.role,
                    content=msg.content,
                    timestamp=msg.timestamp,
                    tool_events_json=json.dumps(msg.tool_events or [])
                ))

            db.commit()
            return session
        finally:
            db.close()

    def list_all(self, limit: int = 50) -> List[ConversationSession]:
        db: Session = self.session_factory()
        try:
            rows = db.query(ConversationSessionModel).order_by(ConversationSessionModel.updated_at.desc()).limit(limit).all()
            sessions = []
            for m in rows:
                messages = []
                for msg_m in m.messages:
                    tool_events = json.loads(msg_m.tool_events_json or "[]")
                    messages.append(ConversationMessage(
                        role=msg_m.role,
                        content=msg_m.content,
                        timestamp=msg_m.timestamp,
                        tool_events=tool_events
                    ))
                sessions.append(ConversationSession(
                    conversation_id=m.conversation_id,
                    user_id=m.user_id,
                    active_sample_id=m.active_sample_id,
                    target_end_use=m.target_end_use,
                    created_at=m.created_at,
                    updated_at=m.updated_at,
                    messages=messages,
                    metadata=json.loads(m.metadata_json or "{}")
                ))
            return sessions
        finally:
            db.close()

    def delete(self, conversation_id: str) -> bool:
        db: Session = self.session_factory()
        try:
            deleted = db.query(ConversationSessionModel).filter(ConversationSessionModel.conversation_id == conversation_id).delete()
            db.commit()
            return deleted > 0
        finally:
            db.close()


class SqlAlchemyDecisionRepository:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    def get_by_id(self, decision_id: str) -> Optional[DecisionRecord]:
        db: Session = self.session_factory()
        try:
            m = db.query(DecisionRecordModel).filter(DecisionRecordModel.decision_id == decision_id).first()
            if not m:
                return None
            risk = RiskPrediction(**json.loads(m.risk_json)) if m.risk_json and m.risk_json != "{}" else None
            rec_route = TreatmentRoute(**json.loads(m.recommended_route_json)) if m.recommended_route_json and m.recommended_route_json != "{}" else None
            exp_qual = WaterQuality(**json.loads(m.expected_quality_json)) if m.expected_quality_json and m.expected_quality_json != "{}" else None
            cost = CostDistribution(**json.loads(m.cost_json)) if m.cost_json and m.cost_json != "{}" else None
            return DecisionRecord(
                decision_id=m.decision_id,
                sample_id=m.sample_id,
                created_at=m.created_at,
                risk=risk,
                recommended_route=rec_route,
                expected_quality=exp_qual,
                cost=cost,
                binding_constraints=json.loads(m.binding_constraints_json or "[]"),
                explainability=json.loads(m.explainability_json or "{}"),
                warnings=json.loads(m.warnings_json or "[]"),
                approval_required=m.approval_required,
                approval_status=ApprovalStatus(m.approval_status) if m.approval_status else ApprovalStatus.PENDING,
                versions=json.loads(m.versions_json or "{}")
            )
        finally:
            db.close()

    def save(self, record: DecisionRecord) -> DecisionRecord:
        db: Session = self.session_factory()
        try:
            m = db.query(DecisionRecordModel).filter(DecisionRecordModel.decision_id == record.decision_id).first()
            if not m:
                m = DecisionRecordModel(decision_id=record.decision_id)
                db.add(m)

            m.sample_id = record.sample_id
            m.created_at = record.created_at
            m.risk_json = record.risk.model_dump_json() if record.risk else "{}"
            m.recommended_route_json = record.recommended_route.model_dump_json() if record.recommended_route else "{}"
            m.expected_quality_json = record.expected_quality.model_dump_json() if record.expected_quality else "{}"
            m.cost_json = record.cost.model_dump_json() if record.cost else "{}"
            m.binding_constraints_json = json.dumps(record.binding_constraints or [])
            m.explainability_json = json.dumps(record.explainability or {})
            m.warnings_json = json.dumps(record.warnings or [])
            m.approval_required = record.approval_required
            m.approval_status = record.approval_status.value if record.approval_status else "pending"
            m.versions_json = json.dumps(record.versions or {})

            db.commit()
            return record
        finally:
            db.close()


class SqlAlchemyApprovalRepository:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    def get_by_id(self, approval_id: str) -> Optional[ApprovalRecord]:
        db: Session = self.session_factory()
        try:
            m = db.query(ApprovalRecordModel).filter(ApprovalRecordModel.approval_id == approval_id).first()
            if not m:
                return None
            return ApprovalRecord(
                approval_id=m.approval_id,
                decision_id=m.decision_id,
                status=ApprovalStatus(m.status) if m.status else ApprovalStatus.PENDING,
                engineer_id=m.engineer_id,
                operator_id=m.operator_id,
                hardware_execution_authorized=m.hardware_execution_authorized,
                created_at=m.created_at,
                approved_at=m.approved_at,
                notes=m.notes
            )
        finally:
            db.close()

    def save(self, approval: ApprovalRecord) -> ApprovalRecord:
        db: Session = self.session_factory()
        try:
            m = db.query(ApprovalRecordModel).filter(ApprovalRecordModel.approval_id == approval.approval_id).first()
            if not m:
                m = ApprovalRecordModel(approval_id=approval.approval_id)
                db.add(m)

            m.decision_id = approval.decision_id
            m.status = approval.status.value if approval.status else "pending"
            m.engineer_id = approval.engineer_id
            m.operator_id = approval.operator_id
            m.hardware_execution_authorized = approval.hardware_execution_authorized
            m.created_at = approval.created_at
            m.approved_at = approval.approved_at
            m.notes = approval.notes

            db.commit()
            return approval
        finally:
            db.close()


class SqlAlchemyReportRepository:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    def get_by_id(self, report_id: str) -> Optional[ReportMetadata]:
        db: Session = self.session_factory()
        try:
            m = db.query(ReportMetadataModel).filter(ReportMetadataModel.report_id == report_id).first()
            if not m:
                return None
            return ReportMetadata(
                report_id=m.report_id,
                report_type=ReportType(m.report_type),
                title=m.title,
                sample_id=m.sample_id,
                operator_id=m.operator_id,
                conversation_id=m.conversation_id,
                created_at=m.created_at,
                file_path=m.file_path,
                file_size_bytes=m.file_size_bytes,
                page_count=m.page_count,
                provenance=ProvenanceType(m.provenance) if m.provenance else ProvenanceType.DEMO_SYNTHETIC,
                execution_mode=m.execution_mode,
                is_valid=m.is_valid,
                sections_included=json.loads(m.sections_included_json or "[]")
            )
        finally:
            db.close()

    def save(self, report: ReportMetadata) -> ReportMetadata:
        db: Session = self.session_factory()
        try:
            m = db.query(ReportMetadataModel).filter(ReportMetadataModel.report_id == report.report_id).first()
            if not m:
                m = ReportMetadataModel(report_id=report.report_id)
                db.add(m)

            m.report_type = report.report_type.value
            m.title = report.title
            m.sample_id = report.sample_id
            m.operator_id = report.operator_id
            m.conversation_id = report.conversation_id
            m.created_at = report.created_at
            m.file_path = report.file_path
            m.file_size_bytes = report.file_size_bytes
            m.page_count = report.page_count
            m.provenance = report.provenance.value if hasattr(report, 'provenance') else "DEMO_SYNTHETIC"
            m.execution_mode = report.execution_mode
            m.is_valid = report.is_valid
            m.sections_included_json = json.dumps(report.sections_included or [])

            db.commit()
            return report
        finally:
            db.close()

    def list_by_operator(self, operator_id: str, limit: int = 50) -> List[ReportMetadata]:
        db: Session = self.session_factory()
        try:
            query = db.query(ReportMetadataModel)
            if operator_id != "admin":
                query = query.filter(ReportMetadataModel.operator_id == operator_id)
            rows = query.order_by(ReportMetadataModel.created_at.desc()).limit(limit).all()
            return [
                ReportMetadata(
                    report_id=m.report_id,
                    report_type=ReportType(m.report_type),
                    title=m.title,
                    sample_id=m.sample_id,
                    operator_id=m.operator_id,
                    conversation_id=m.conversation_id,
                    created_at=m.created_at,
                    file_path=m.file_path,
                    file_size_bytes=m.file_size_bytes,
                    page_count=m.page_count,
                    provenance=ProvenanceType(m.provenance) if m.provenance else ProvenanceType.DEMO_SYNTHETIC,
                    execution_mode=m.execution_mode,
                    is_valid=m.is_valid,
                    sections_included=json.loads(m.sections_included_json or "[]")
                )
                for m in rows
            ]
        finally:
            db.close()

    def list_all(self, limit: int = 50) -> List[ReportMetadata]:
        return self.list_by_operator("admin", limit=limit)

