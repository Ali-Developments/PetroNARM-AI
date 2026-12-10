from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class QualityFlag(str, Enum):
    VALID = "valid"
    SUSPECT = "suspect"
    INVALID = "invalid"
    MISSING = "missing"
    STALE = "stale"
    OOD = "ood"


class ExecutionMode(str, Enum):
    DEMO = "DEMO"
    REAL = "REAL"


class ProvenanceType(str, Enum):
    DEMO_SYNTHETIC = "DEMO_SYNTHETIC"
    MOCK_ADAPTER = "MOCK_ADAPTER"
    REAL_LAB_MEASUREMENT = "REAL_LAB_MEASUREMENT"
    REAL_MODEL_OUTPUT = "REAL_MODEL_OUTPUT"
    ENGINEERING_RULE = "ENGINEERING_RULE"
    HUMAN_APPROVED = "HUMAN_APPROVED"


class WaterSampleMetadata(BaseModel):
    sensor_id: Optional[str] = None
    dilution_factor: Optional[float] = 1.0
    confidence: Optional[float] = 1.0
    calibration_status: Optional[str] = "valid"
    operator_notes: Optional[str] = None


class OptionalWaterMeasurements(BaseModel):
    ca_mg_l: Optional[float] = None
    mg_mg_l: Optional[float] = None
    k_mg_l: Optional[float] = None
    ba_mg_l: Optional[float] = None
    sr_mg_l: Optional[float] = None
    so4_mg_l: Optional[float] = None
    cl_mg_l: Optional[float] = None
    hco3_mg_l: Optional[float] = None
    tss_mg_l: Optional[float] = None
    extra_ions: Dict[str, Any] = Field(default_factory=dict)


class WaterSample(BaseModel):
    sample_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    ph: Optional[float] = None
    temperature_c: Optional[float] = None
    ec_ms_cm: Optional[float] = None
    tds_mg_l: Optional[float] = None
    turbidity_ntu: Optional[float] = None
    oil_mg_l: Optional[float] = None
    flow_rate_l_min: Optional[float] = None
    optional_measurements: OptionalWaterMeasurements = Field(default_factory=OptionalWaterMeasurements)
    source: str = "sensor"  # sensor, lab, manual, simulation
    provenance: ProvenanceType = ProvenanceType.DEMO_SYNTHETIC
    scenario_name: Optional[str] = None
    quality_flag: QualityFlag = QualityFlag.VALID
    metadata: WaterSampleMetadata = Field(default_factory=WaterSampleMetadata)


class WaterQuality(BaseModel):
    ph: Optional[float] = None
    temperature_c: Optional[float] = None
    ec_ms_cm: Optional[float] = None
    tds_mg_l: Optional[float] = None
    turbidity_ntu: Optional[float] = None
    oil_mg_l: Optional[float] = None
    tss_mg_l: Optional[float] = None


class ValidationResult(BaseModel):
    sample_id: str
    quality_flag: QualityFlag
    is_valid_for_inference: bool
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
