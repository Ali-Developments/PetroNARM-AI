from app.domain.interfaces import RiskService
from app.schemas.risk import RiskPrediction, RiskLevel
from app.schemas.water import WaterSample


class MockRiskService:
    """Mock Risk Service representing Rana + Hesham's upcoming Risk Model."""

    def __init__(self, model_version: str = "mock-v1"):
        self.model_version = model_version

    def predict_risk(self, sample: WaterSample) -> RiskPrediction:
        oil = sample.oil_mg_l or 0.0
        turbidity = sample.turbidity_ntu or 0.0
        tds = sample.tds_mg_l or 0.0

        risk_types = []
        warnings = []

        # Out-of-distribution (OOD) check simulation
        ood_flag = False
        if tds > 250000.0 or oil > 2000.0:
            ood_flag = True
            warnings.append("Sample parameters exceed nominal training distribution limits (OOD).")

        # Heuristic mock logic
        if oil >= 100.0 or turbidity >= 70.0:
            level = RiskLevel.HIGH
            score = 0.84
            risk_types = ["oil_fouling", "scaling"]
        elif oil >= 30.0 or turbidity >= 30.0:
            level = RiskLevel.MODERATE
            score = 0.52
            risk_types = ["oil_fouling"]
        else:
            level = RiskLevel.LOW
            score = 0.18
            risk_types = []

        return RiskPrediction(
            risk_level=level,
            risk_score=score,
            risk_types=risk_types,
            confidence=0.90 if not ood_flag else 0.45,
            ood_flag=ood_flag,
            warnings=warnings,
            model_version=self.model_version,
            is_synthetic=True
        )
