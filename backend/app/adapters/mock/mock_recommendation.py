from typing import List, Optional
from app.domain.interfaces import RecommendationService, TreatmentModuleService
from app.schemas.module import OperatingConditions
from app.schemas.route import RejectedRoute, RouteSearchResponse, TreatmentRoute
from app.schemas.water import WaterQuality, WaterSample


class MockRecommendationService:
    """Mock Recommendation Service representing Nada + Rana's route optimization logic."""

    def __init__(self, module_service: TreatmentModuleService, model_version: str = "mock-v1"):
        self.module_service = module_service
        self.model_version = model_version

    def search_valid_routes(
        self,
        sample: WaterSample,
        target_end_use: str
    ) -> RouteSearchResponse:
        inlet = WaterQuality(
            ph=sample.ph or 7.0,
            temperature_c=sample.temperature_c,
            ec_ms_cm=sample.ec_ms_cm,
            tds_mg_l=sample.tds_mg_l or 60000.0,
            turbidity_ntu=sample.turbidity_ntu or 80.0,
            oil_mg_l=sample.oil_mg_l or 100.0,
            tss_mg_l=(sample.optional_measurements.tss_mg_l if sample.optional_measurements else None) or 50.0
        )

        # Standard placeholder candidate routes per Section 15
        candidate_trains = [
            ("R-01", ["flotation"]),
            ("R-02", ["flotation", "media_filtration"]),
            ("R-03", ["hydrocyclone", "media_filtration"]),
            ("R-04", ["flotation", "media_filtration", "desalination"]),
        ]

        # Target constraints (matching config/constraints.yaml)
        # Unfinalized parameters (e.g. max_tds_mg_l for reinjection) are null/TBD per Section 16 & 29
        tbd_parameters = []
        if target_end_use == "subsurface_reinjection":
            max_oil = 15.0
            max_tss = 10.0
            max_turb = 15.0
            tbd_parameters = ["max_tds_mg_l", "scaling_compatibility", "bacteria"]
        elif target_end_use == "surface_discharge":
            max_oil = 5.0
            max_tss = 30.0
            max_turb = 10.0
            tbd_parameters = ["max_particle_size_um"]
        elif target_end_use == "agricultural_reuse":
            max_oil = 1.0
            max_tss = 10.0
            max_turb = 5.0
            tbd_parameters = ["max_particle_size_um"]
        else:
            max_oil = 15.0
            max_tss = 10.0
            max_turb = 15.0

        valid_routes: List[TreatmentRoute] = []
        rejected_routes: List[RejectedRoute] = []
        response_warnings: List[str] = []

        if tbd_parameters:
            response_warnings.append(
                f"Target end-use '{target_end_use}' contains unfinalized (TBD) specifications: {', '.join(tbd_parameters)}. Compliance is conditional and cannot be certified."
            )

        conditions = OperatingConditions(flow_rate_l_min=sample.flow_rate_l_min or 1.8)

        for route_id, modules in candidate_trains:
            current_quality = inlet
            for mod in modules:
                pred = self.module_service.predict_module_output(mod, current_quality, conditions)
                current_quality = pred.predicted_outlet_quality

            # Check constraints
            failed = []
            if (current_quality.oil_mg_l or 0.0) > max_oil:
                failed.append(f"Outlet oil {current_quality.oil_mg_l} mg/L exceeds limit {max_oil} mg/L")
            if (current_quality.tss_mg_l or 0.0) > max_tss:
                failed.append(f"Outlet TSS {current_quality.tss_mg_l} mg/L exceeds limit {max_tss} mg/L")
            if (current_quality.turbidity_ntu or 0.0) > max_turb:
                failed.append(f"Outlet turbidity {current_quality.turbidity_ntu} NTU exceeds limit {max_turb} NTU")

            if failed:
                rejected_routes.append(
                    RejectedRoute(
                        route_id=route_id,
                        modules=modules,
                        rejection_reason="; ".join(failed),
                        failed_constraints=failed
                    )
                )
            else:
                binding = [
                    f"max_oil_mg_l: {max_oil} (achieved {current_quality.oil_mg_l})",
                    f"max_tss_mg_l: {max_tss} (achieved {current_quality.tss_mg_l})"
                ]
                
                route_warnings = []
                if tbd_parameters:
                    # ISSUE-03: Compliance must NOT be reported as true when constraints are TBD
                    meets_target = None
                    compliance_status = "unverified_tbd"
                    route_warnings.append(
                        f"Compliance unverified: {', '.join(tbd_parameters)} specifications remain TBD."
                    )
                else:
                    meets_target = True
                    compliance_status = "verified"

                valid_routes.append(
                    TreatmentRoute(
                        route_id=route_id,
                        modules=modules,
                        expected_outlet_quality=current_quality,
                        meets_target=meets_target,
                        compliance_status=compliance_status,
                        binding_constraints=binding,
                        estimated_rank=len(valid_routes) + 1,
                        warnings=route_warnings
                    )
                )

        return RouteSearchResponse(
            target_end_use=target_end_use,
            valid_routes=valid_routes,
            rejected_routes=rejected_routes,
            warnings=response_warnings,
            model_version=self.model_version,
            is_synthetic=True
        )
