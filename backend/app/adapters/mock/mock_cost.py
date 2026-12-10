from app.domain.interfaces import CostService
from app.schemas.cost import CostBreakdown, CostDistribution, EconomicComparison, RouteEconomics
from app.schemas.route import TreatmentRoute
from app.schemas.water import WaterQuality


class MockCostService:
    """Mock Cost Service representing Ahmed + Aya (technical costs) and Ali + Roya (economic interpretation)."""

    def __init__(self, model_version: str = "mock-v1", baseline_disposal_cost: float = 3.50):
        self.model_version = model_version
        self.baseline_disposal_cost = baseline_disposal_cost

    def estimate_route_cost(
        self,
        route: TreatmentRoute,
        inlet: WaterQuality,
        flow_rate_m3_day: float = 500.0
    ) -> RouteEconomics:
        # Technical cost estimation based on active modules
        num_modules = len(route.modules)

        # Baseline module costs
        energy = 0.20 * num_modules
        chemicals = 0.15 * num_modules
        maint = 0.08 * num_modules
        media = 0.06 if "media_filtration" in route.modules else 0.0
        capex = 0.25 * num_modules

        # Desalination has higher energy & capex
        if "desalination" in route.modules:
            energy += 1.80
            capex += 0.90
            chemicals += 0.40

        total_treatment = round(energy + chemicals + maint + media + capex, 2)

        p50 = total_treatment
        p10 = round(p50 * 0.85, 2)
        p90 = round(p50 * 1.25, 2)

        # Economic interpretation
        net_saving = round(max(0.0, self.baseline_disposal_cost - total_treatment), 2)
        daily_savings = round(net_saving * flow_rate_m3_day, 2)
        saving_pct = round((net_saving / self.baseline_disposal_cost) * 100.0, 1) if self.baseline_disposal_cost > 0 else 0.0

        breakdown = CostBreakdown(
            energy_cost=round(energy, 2),
            chemical_cost=round(chemicals, 2),
            maintenance_cost=round(maint, 2),
            media_replacement_cost=round(media, 2),
            capex_amortized=round(capex, 2),
            transport_cost=0.0,
            disposal_cost=0.0,
            reinjection_cost=0.15,
            total_treatment_cost=total_treatment,
            unit="USD/m3"
        )

        distribution = CostDistribution(
            p10=p10,
            p50=p50,
            p90=p90,
            unit="USD/m3"
        )

        comparison = EconomicComparison(
            baseline_disposal_cost_usd_m3=self.baseline_disposal_cost,
            net_saving_usd_m3=net_saving,
            saving_percent=saving_pct,
            daily_savings_usd=daily_savings,
            freshwater_replacement_credit_usd_m3=0.80
        )

        return RouteEconomics(
            route_id=route.route_id,
            cost_breakdown=breakdown,
            distribution=distribution,
            economic_comparison=comparison,
            confidence=0.92,
            model_version=self.model_version,
            is_synthetic=True
        )
