from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
import uuid

from langsmith import traceable

from app.domain.interfaces import (
    CostService,
    ExplainabilityService,
    RecommendationService,
    RiskService,
    TreatmentModuleService,
    ValidationService,
)
from app.repositories.interfaces import DecisionRepository, SampleRepository
from app.schemas.cost import RouteEconomics
from app.schemas.decision import ApprovalStatus, DecisionRecord
from app.schemas.explain import SHAPExplanation
from app.schemas.module import ModulePrediction, OperatingConditions
from app.schemas.report import ReportGenerationResult, ReportType
from app.schemas.risk import RiskPrediction
from app.schemas.route import RouteSearchResponse, TreatmentRoute
from app.schemas.water import ValidationResult, WaterQuality, WaterSample
from app.services.reporting.report_generator import DynamicReportService


class EngineeringToolbox:
    """Suite of deterministic engineering tools wrapping PW-ADAPT backend domain services."""

    def __init__(
        self,
        sample_repo: SampleRepository,
        decision_repo: DecisionRepository,
        validation_service: ValidationService,
        risk_service: RiskService,
        module_service: TreatmentModuleService,
        recommendation_service: RecommendationService,
        cost_service: CostService,
        explainability_service: ExplainabilityService,
        report_service: Optional[DynamicReportService] = None,
    ):
        self.sample_repo = sample_repo
        self.decision_repo = decision_repo
        self.validation_service = validation_service
        self.risk_service = risk_service
        self.module_service = module_service
        self.recommendation_service = recommendation_service
        self.cost_service = cost_service
        self.explainability_service = explainability_service
        self.report_service = report_service or DynamicReportService()

    @traceable(name="Tool: get_water_sample", run_type="tool")
    def get_water_sample(self, sample_id: str) -> Optional[WaterSample]:
        """Retrieve actual physical measurements and metadata for a water sample record."""
        return self.sample_repo.get_by_id(sample_id)

    @traceable(name="Tool: validate_sample", run_type="tool")
    def validate_sample(self, sample: WaterSample) -> ValidationResult:
        """Validate physical bounds, sensor drift, and data freshness."""
        return self.validation_service.validate_sample(sample)

    @traceable(name="Tool: compare_water_samples", run_type="tool")
    def compare_water_samples(self, sample_id_a: str, sample_id_b: str) -> Dict[str, Any]:
        """Perform side-by-side delta analysis between two water samples."""
        s_a = self.sample_repo.get_by_id(sample_id_a)
        s_b = self.sample_repo.get_by_id(sample_id_b)

        if not s_a:
            raise ValueError(f"Sample '{sample_id_a}' not found in repository.")
        if not s_b:
            raise ValueError(f"Sample '{sample_id_b}' not found in repository.")

        def diff(val_a: Optional[float], val_b: Optional[float]) -> Optional[float]:
            if val_a is not None and val_b is not None:
                return round(val_b - val_a, 2)
            return None

        deltas = {
            "ph_delta": diff(s_a.ph, s_b.ph),
            "temperature_c_delta": diff(s_a.temperature_c, s_b.temperature_c),
            "ec_ms_cm_delta": diff(s_a.ec_ms_cm, s_b.ec_ms_cm),
            "tds_mg_l_delta": diff(s_a.tds_mg_l, s_b.tds_mg_l),
            "turbidity_ntu_delta": diff(s_a.turbidity_ntu, s_b.turbidity_ntu),
            "oil_mg_l_delta": diff(s_a.oil_mg_l, s_b.oil_mg_l),
        }

        return {
            "sample_a": s_a.model_dump(),
            "sample_b": s_b.model_dump(),
            "parameter_deltas": deltas,
            "timestamp_a": s_a.timestamp.isoformat(),
            "timestamp_b": s_b.timestamp.isoformat(),
        }

    @traceable(name="Tool: get_risk_prediction", run_type="tool")
    def get_risk_prediction(self, sample: WaterSample) -> RiskPrediction:
        """Infer water operational risk score, risk level, and scaling/fouling hazards."""
        return self.risk_service.predict_risk(sample)

    @traceable(name="Tool: get_shap_explanation", run_type="tool")
    def get_shap_explanation(self, sample: WaterSample) -> SHAPExplanation:
        """Extract SHAP local feature attributions specifically explaining the Risk Model."""
        return self.explainability_service.get_risk_explanation(sample)

    @traceable(name="Tool: evaluate_treatment_modules", run_type="tool")
    def evaluate_treatment_modules(
        self,
        sample: WaterSample,
        module_names: Optional[List[str]] = None
    ) -> List[ModulePrediction]:
        """Evaluate individual unit process performances under current water conditions."""
        inlet = WaterQuality(
            ph=sample.ph or 7.0,
            temperature_c=sample.temperature_c,
            ec_ms_cm=sample.ec_ms_cm,
            tds_mg_l=sample.tds_mg_l or 60000.0,
            turbidity_ntu=sample.turbidity_ntu or 80.0,
            oil_mg_l=sample.oil_mg_l or 100.0,
            tss_mg_l=(sample.optional_measurements.tss_mg_l if sample.optional_measurements else None) or 50.0
        )
        conditions = OperatingConditions(flow_rate_l_min=sample.flow_rate_l_min or 1.8)

        target_modules = module_names or ["flotation", "media_filtration", "hydrocyclone", "desalination"]
        results = []
        for mod in target_modules:
            pred = self.module_service.predict_module_output(mod, inlet, conditions)
            results.append(pred)
        return results

    @traceable(name="Tool: get_feasible_routes", run_type="tool")
    def get_feasible_routes(
        self,
        sample: WaterSample,
        target_end_use: str = "subsurface_reinjection"
    ) -> RouteSearchResponse:
        """Search and rank multi-stage treatment sequences meeting regulatory constraints."""
        return self.recommendation_service.search_valid_routes(sample, target_end_use)

    @traceable(name="Tool: compare_treatment_routes", run_type="tool")
    def compare_treatment_routes(
        self,
        sample: WaterSample,
        target_end_use: str = "subsurface_reinjection"
    ) -> Dict[str, Any]:
        """Compare all candidate routes economically and technically."""
        route_search = self.recommendation_service.search_valid_routes(sample, target_end_use)
        inlet = WaterQuality(
            ph=sample.ph,
            temperature_c=sample.temperature_c,
            ec_ms_cm=sample.ec_ms_cm,
            tds_mg_l=sample.tds_mg_l,
            turbidity_ntu=sample.turbidity_ntu,
            oil_mg_l=sample.oil_mg_l
        )

        comparison = []
        for r in route_search.valid_routes:
            cost = self.cost_service.estimate_route_cost(r, inlet)
            comparison.append({
                "route_id": r.route_id,
                "modules": r.modules,
                "expected_outlet": r.expected_outlet_quality.model_dump(),
                "cost_p50": cost.distribution.p50,
                "daily_savings_usd": cost.economic_comparison.daily_savings_usd,
                "compliance_status": r.compliance_status,
                "binding_constraints": r.binding_constraints
            })

        return {
            "target_end_use": target_end_use,
            "valid_routes_count": len(route_search.valid_routes),
            "rejected_routes_count": len(route_search.rejected_routes),
            "candidate_comparisons": comparison,
            "rejected_routes": [rej.model_dump() for rej in route_search.rejected_routes],
            "warnings": route_search.warnings
        }

    @traceable(name="Tool: estimate_treatment_cost", run_type="tool")
    def estimate_treatment_cost(
        self,
        route: TreatmentRoute,
        sample: WaterSample,
        flow_rate_m3_day: float = 500.0
    ) -> RouteEconomics:
        """Estimate technical OPEX breakdown and lifecycle savings for a treatment route."""
        inlet = WaterQuality(
            ph=sample.ph,
            temperature_c=sample.temperature_c,
            ec_ms_cm=sample.ec_ms_cm,
            tds_mg_l=sample.tds_mg_l,
            turbidity_ntu=sample.turbidity_ntu,
            oil_mg_l=sample.oil_mg_l
        )
        return self.cost_service.estimate_route_cost(route, inlet, flow_rate_m3_day=flow_rate_m3_day)

    @traceable(name="Tool: generate_engineering_report", run_type="tool")
    def generate_engineering_report(
        self,
        sample_id: str,
        target_end_use: str = "subsurface_reinjection"
    ) -> Dict[str, Any]:
        """Synthesize an authoritative engineering report grounded in current system data."""
        sample = self.sample_repo.get_by_id(sample_id)
        if not sample:
            raise ValueError(f"Sample '{sample_id}' not found.")

        val = self.validation_service.validate_sample(sample)
        risk = self.risk_service.predict_risk(sample)
        shap = self.explainability_service.get_risk_explanation(sample)
        routes = self.recommendation_service.search_valid_routes(sample, target_end_use)

        selected_route = routes.valid_routes[0] if routes.valid_routes else None
        cost = None
        if selected_route:
            inlet = WaterQuality(oil_mg_l=sample.oil_mg_l, turbidity_ntu=sample.turbidity_ntu, tds_mg_l=sample.tds_mg_l, ph=sample.ph)
            cost = self.cost_service.estimate_route_cost(selected_route, inlet)

        dec_id = f"DEC-{uuid.uuid4().hex[:8].upper()}"
        top_features = [f.model_dump() for f in shap.top_features] if shap else []

        record = DecisionRecord(
            decision_id=dec_id,
            sample_id=sample_id,
            created_at=datetime.now(timezone.utc),
            risk=risk,
            recommended_route=selected_route,
            expected_quality=selected_route.expected_outlet_quality if selected_route else None,
            cost=cost.distribution if cost else None,
            binding_constraints=selected_route.binding_constraints if selected_route else [],
            explainability={"top_features": top_features},
            warnings=routes.warnings + val.warnings,
            approval_required=True,
            approval_status=ApprovalStatus.PENDING,
            versions={"architecture": "0.1.0-mock", "agent": "copilot-v2"}
        )
        self.decision_repo.save(record)

        return {
            "decision_id": dec_id,
            "sample_id": sample_id,
            "validation": val.model_dump(),
            "risk": risk.model_dump(),
            "shap": shap.model_dump(),
            "recommended_route": selected_route.model_dump() if selected_route else None,
            "cost": cost.model_dump() if cost else None,
            "approval_required": True,
            "is_synthetic": True,
            "model_version": "mock-v1"
        }

    @traceable(name="Tool: generate_engineering_report_pdf", run_type="tool")
    def generate_engineering_report_pdf(
        self,
        sample_id: str,
        report_type: ReportType = ReportType.COMPLETE_ASSESSMENT,
        target_end_use: str = "subsurface_reinjection",
        operator_id: str = "engineer_operator",
        conversation_id: Optional[str] = None,
        custom_title: Optional[str] = None,
        execution_mode: str = "DEMO"
    ) -> ReportGenerationResult:
        """Dynamically generate, compile, and store a publication-grade PDF engineering report."""
        sample = self.sample_repo.get_by_id(sample_id)
        if not sample:
            raise ValueError(f"Sample '{sample_id}' not found in repository.")

        # Gather relevant data for report sections
        data: Dict[str, Any] = {}
        try:
            data["risk_result"] = self.risk_service.predict_risk(sample)
        except Exception:
            pass
        try:
            data["shap_result"] = self.explainability_service.get_risk_explanation(sample)
        except Exception:
            pass
        try:
            data["routes_result"] = self.recommendation_service.search_valid_routes(sample, target_end_use)
            if data["routes_result"].valid_routes:
                sel_route = data["routes_result"].valid_routes[0]
                inlet = WaterQuality(oil_mg_l=sample.oil_mg_l, turbidity_ntu=sample.turbidity_ntu, tds_mg_l=sample.tds_mg_l, ph=sample.ph)
                data["cost_result"] = self.cost_service.estimate_route_cost(sel_route, inlet)
        except Exception:
            pass

        return self.report_service.generate_report(
            report_type=report_type,
            sample=sample,
            data=data,
            operator_id=operator_id,
            conversation_id=conversation_id,
            target_end_use=target_end_use,
            custom_title=custom_title,
            execution_mode=execution_mode
        )


