from typing import Dict, List, Optional
from datetime import datetime, timezone
from app.schemas.water import (
    WaterSample,
    OptionalWaterMeasurements,
    WaterSampleMetadata,
    QualityFlag,
    ProvenanceType,
)


class InMemorySampleRepository:
    def __init__(self):
        self._samples: Dict[str, WaterSample] = {}
        self._seed_scenarios()

    def _seed_scenarios(self):
        # Scenario 1: Baseline Permian Produced Water
        s1 = WaterSample(
            sample_id="PW-001",
            timestamp=datetime(2026, 10, 12, 12, 0, 0, tzinfo=timezone.utc),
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
                tss_mg_l=65.0,
            ),
            source="sensor",
            provenance=ProvenanceType.DEMO_SYNTHETIC,
            scenario_name="Permian Basin Baseline (High Oil & Scaling)",
            quality_flag=QualityFlag.VALID,
            metadata=WaterSampleMetadata(
                sensor_id="EC-01",
                dilution_factor=20.0,
                confidence=0.93,
                operator_notes="Standard high-salinity baseline mock scenario from Section 12"
            )
        )

        # Scenario 2: Hypersaline Deep Formation Water (Severe Souring/Scaling Risk)
        s2 = WaterSample(
            sample_id="PW-002",
            timestamp=datetime(2026, 10, 15, 9, 30, 0, tzinfo=timezone.utc),
            ph=6.1,
            temperature_c=42.0,
            ec_ms_cm=240.0,
            tds_mg_l=180000.0,
            turbidity_ntu=25.0,
            oil_mg_l=35.0,
            flow_rate_l_min=2.2,
            optional_measurements=OptionalWaterMeasurements(
                ca_mg_l=4800.0,
                mg_mg_l=1200.0,
                ba_mg_l=45.0,
                sr_mg_l=60.0,
                so4_mg_l=450.0,
                cl_mg_l=110000.0,
                tss_mg_l=30.0,
            ),
            source="sensor",
            provenance=ProvenanceType.DEMO_SYNTHETIC,
            scenario_name="Hypersaline Deep Formation (Severe Scaling & Souring Risk)",
            quality_flag=QualityFlag.VALID,
            metadata=WaterSampleMetadata(
                sensor_id="EC-02",
                dilution_factor=50.0,
                confidence=0.91,
                operator_notes="Extremely high TDS and sulfate; BaSO4 precipitation hazard"
            )
        )

        # Scenario 3: Heavy Emulsion Wellhead Fluid (Severe Fouling Hazard)
        s3 = WaterSample(
            sample_id="PW-003",
            timestamp=datetime(2026, 10, 18, 16, 45, 0, tzinfo=timezone.utc),
            ph=7.9,
            temperature_c=28.0,
            ec_ms_cm=42.0,
            tds_mg_l=28000.0,
            turbidity_ntu=310.0,
            oil_mg_l=480.0,
            flow_rate_l_min=1.5,
            optional_measurements=OptionalWaterMeasurements(
                ca_mg_l=600.0,
                mg_mg_l=180.0,
                ba_mg_l=5.0,
                sr_mg_l=8.0,
                so4_mg_l=80.0,
                cl_mg_l=16000.0,
                tss_mg_l=220.0,
            ),
            source="sensor",
            provenance=ProvenanceType.DEMO_SYNTHETIC,
            scenario_name="Heavy Oil Emulsion Stream (Severe Fouling Hazard)",
            quality_flag=QualityFlag.VALID,
            metadata=WaterSampleMetadata(
                sensor_id="OPT-03",
                dilution_factor=10.0,
                confidence=0.88,
                operator_notes="Severe emulsion; requires two-stage primary separation before filtration"
            )
        )

        # Scenario 4: Treated / Polished Effluent (Compliant Reinjection Stream)
        s4 = WaterSample(
            sample_id="PW-004",
            timestamp=datetime(2026, 10, 20, 11, 15, 0, tzinfo=timezone.utc),
            ph=7.4,
            temperature_c=25.0,
            ec_ms_cm=7.1,
            tds_mg_l=4500.0,
            turbidity_ntu=0.6,
            oil_mg_l=1.2,
            flow_rate_l_min=2.0,
            optional_measurements=OptionalWaterMeasurements(
                ca_mg_l=45.0,
                mg_mg_l=12.0,
                ba_mg_l=0.1,
                sr_mg_l=0.2,
                so4_mg_l=15.0,
                cl_mg_l=2600.0,
                tss_mg_l=1.0,
            ),
            source="sensor",
            provenance=ProvenanceType.DEMO_SYNTHETIC,
            scenario_name="Post-Treatment Polished Effluent (Reinjection Compliant)",
            quality_flag=QualityFlag.VALID,
            metadata=WaterSampleMetadata(
                sensor_id="POL-01",
                dilution_factor=1.0,
                confidence=0.98,
                operator_notes="Polished train output; low risk, verified compliant for reinjection"
            )
        )

        for s in [s1, s2, s3, s4]:
            self._samples[s.sample_id] = s

    def get_by_id(self, sample_id: str) -> Optional[WaterSample]:
        return self._samples.get(sample_id)

    def save(self, sample: WaterSample) -> WaterSample:
        self._samples[sample.sample_id] = sample
        return sample

    def list_all(self, limit: int = 50) -> List[WaterSample]:
        return list(self._samples.values())[:limit]
