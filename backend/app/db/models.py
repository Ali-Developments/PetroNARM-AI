import json
from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    String,
    Float,
    Boolean,
    DateTime,
    Integer,
    Text,
    ForeignKey,
)
from sqlalchemy.orm import relationship
from app.db.session import Base


class WaterSampleModel(Base):
    __tablename__ = "water_samples"

    sample_id = Column(String(64), primary_key=True, index=True)
    timestamp = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    ph = Column(Float, nullable=True)
    temperature_c = Column(Float, nullable=True)
    ec_ms_cm = Column(Float, nullable=True)
    tds_mg_l = Column(Float, nullable=True)
    turbidity_ntu = Column(Float, nullable=True)
    oil_mg_l = Column(Float, nullable=True)
    flow_rate_l_min = Column(Float, nullable=True)
    optional_measurements_json = Column(Text, default="{}")
    source = Column(String(32), default="sensor")
    provenance = Column(String(32), default="DEMO_SYNTHETIC")
    scenario_name = Column(String(128), nullable=True)
    quality_flag = Column(String(32), default="valid")
    metadata_json = Column(Text, default="{}")


class ConversationSessionModel(Base):
    __tablename__ = "conversation_sessions"

    conversation_id = Column(String(64), primary_key=True, index=True)
    user_id = Column(String(64), default="engineer_operator", index=True)
    active_sample_id = Column(String(64), default="PW-001")
    target_end_use = Column(String(64), default="subsurface_reinjection")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    metadata_json = Column(Text, default="{}")

    messages = relationship("ConversationMessageModel", back_populates="session", cascade="all, delete-orphan", order_by="ConversationMessageModel.id")


class ConversationMessageModel(Base):
    __tablename__ = "conversation_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    conversation_id = Column(String(64), ForeignKey("conversation_sessions.conversation_id", ondelete="CASCADE"), index=True)
    role = Column(String(32), nullable=False)
    content = Column(Text, nullable=False)
    timestamp = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    tool_events_json = Column(Text, default="[]")

    session = relationship("ConversationSessionModel", back_populates="messages")


class DecisionRecordModel(Base):
    __tablename__ = "decision_records"

    decision_id = Column(String(64), primary_key=True, index=True)
    sample_id = Column(String(64), index=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    risk_json = Column(Text, default="{}")
    recommended_route_json = Column(Text, default="{}")
    expected_quality_json = Column(Text, default="{}")
    cost_json = Column(Text, default="{}")
    binding_constraints_json = Column(Text, default="[]")
    explainability_json = Column(Text, default="{}")
    warnings_json = Column(Text, default="[]")
    approval_required = Column(Boolean, default=True)
    approval_status = Column(String(32), default="pending")
    versions_json = Column(Text, default="{}")


class ApprovalRecordModel(Base):
    __tablename__ = "approval_records"

    approval_id = Column(String(64), primary_key=True, index=True)
    decision_id = Column(String(64), index=True)
    status = Column(String(32), default="pending")
    engineer_id = Column(String(64), nullable=True)
    operator_id = Column(String(64), nullable=True)
    hardware_execution_authorized = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    approved_at = Column(DateTime(timezone=True), nullable=True)
    notes = Column(Text, nullable=True)


class ReportMetadataModel(Base):
    __tablename__ = "report_metadata"

    report_id = Column(String(64), primary_key=True, index=True)
    report_type = Column(String(64), nullable=False)
    title = Column(String(256), nullable=False)
    sample_id = Column(String(64), index=True)
    operator_id = Column(String(64), index=True, default="engineer_operator")
    conversation_id = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    file_path = Column(String(512), nullable=False)
    file_size_bytes = Column(Integer, default=0)
    page_count = Column(Integer, default=1)
    provenance = Column(String(32), default="DEMO_SYNTHETIC")
    execution_mode = Column(String(32), default="DEMO")
    is_valid = Column(Boolean, default=True)
    sections_included_json = Column(Text, default="[]")

