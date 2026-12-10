from app.domain.interfaces import ExplainabilityService
from app.schemas.explain import FeatureContribution, SHAPExplanation
from app.schemas.water import WaterSample


class MockExplainabilityService:
    """Mock Explainability Service providing SHAP feature attributions for ML Risk predictions."""

    def __init__(self, model_version: str = "mock-v1"):
        self.model_version = model_version

    def get_risk_explanation(self, sample: WaterSample) -> SHAPExplanation:
        turb = sample.turbidity_ntu or 0.0
        oil = sample.oil_mg_l or 0.0
        tds = sample.tds_mg_l or 0.0

        base_score = 0.35

        contributions = [
            FeatureContribution(
                feature_name="turbidity_ntu",
                feature_value=turb,
                shap_value=0.28 if turb > 50 else -0.10,
                direction="increases_risk" if turb > 50 else "decreases_risk"
            ),
            FeatureContribution(
                feature_name="oil_mg_l",
                feature_value=oil,
                shap_value=0.21 if oil > 50 else -0.12,
                direction="increases_risk" if oil > 50 else "decreases_risk"
            ),
            FeatureContribution(
                feature_name="tds_mg_l",
                feature_value=tds,
                shap_value=0.08 if tds > 40000 else 0.01,
                direction="increases_risk" if tds > 40000 else "decreases_risk"
            )
        ]

        # Predicted score is base + sum of SHAP values bounded [0, 1]
        raw_pred = base_score + sum(c.shap_value for c in contributions)
        predicted_score = round(max(0.0, min(1.0, raw_pred)), 2)

        return SHAPExplanation(
            sample_id=sample.sample_id,
            base_risk_score=base_score,
            predicted_risk_score=predicted_score,
            top_features=contributions,
            model_version=self.model_version,
            is_synthetic=True
        )
