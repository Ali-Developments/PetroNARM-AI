from datetime import datetime, timezone
from app.domain.interfaces import SensorService
from app.schemas.water import OptionalWaterMeasurements, QualityFlag, WaterSample, WaterSampleMetadata


class MockSensorService:
    """Mock Sensor Service representing Ahmed + Nada's side-stream sensing rig."""

    def __init__(self, sensor_id: str = "EC-01"):
        self.sensor_id = sensor_id

    def get_current_reading(self) -> WaterSample:
        now = datetime.now(timezone.utc)
        return WaterSample(
            sample_id=f"PW-LIVE-{now.strftime('%H%M%S')}",
            timestamp=now,
            ph=7.2,
            temperature_c=31.5,
            ec_ms_cm=85.0,
            tds_mg_l=60000.0,
            turbidity_ntu=82.0,
            oil_mg_l=120.0,
            flow_rate_l_min=1.8,
            optional_measurements=OptionalWaterMeasurements(
                ca_mg_l=1200.0,
                mg_mg_l=450.0,
                ba_mg_l=25.0,
                sr_mg_l=30.0,
                so4_mg_l=150.0,
                cl_mg_l=35000.0,
                tss_mg_l=65.0
            ),
            source="sensor",
            quality_flag=QualityFlag.VALID,
            metadata=WaterSampleMetadata(
                sensor_id=self.sensor_id,
                dilution_factor=20.0,
                confidence=0.94,
                calibration_status="calibrated",
                operator_notes="Synthetic telemetry from side-stream measurement cell"
            )
        )
