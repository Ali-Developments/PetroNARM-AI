from typing import Dict
from app.domain.interfaces import TreatmentModuleService
from app.schemas.module import ModulePrediction, OperatingConditions
from app.schemas.water import WaterQuality


class MockTreatmentModuleService:
    """Mock Treatment Module Service representing Ahmed + Aya's technical models."""

    def __init__(self, model_version: str = "mock-v1"):
        self.model_version = model_version

    def predict_module_output(
        self,
        module_name: str,
        inlet: WaterQuality,
        conditions: OperatingConditions
    ) -> ModulePrediction:
        norm_name = module_name.lower().strip()
        warnings = []

        inlet_oil = inlet.oil_mg_l or 0.0
        inlet_turb = inlet.turbidity_ntu or 0.0
        inlet_tss = inlet.tss_mg_l or 0.0
        inlet_tds = inlet.tds_mg_l or 0.0
        inlet_ph = inlet.ph or 7.0

        if norm_name == "flotation":
            # Flotation primarily removes free/dispersed oil and suspended solids
            oil_removal = 0.79
            turb_removal = 0.63
            tss_removal = 0.69
            tds_removal = 0.0
            energy = 0.45
            chem = 15.0
        elif norm_name == "media_filtration":
            # Media filtration polishes residual oil, turbidity, TSS
            oil_removal = 0.82
            turb_removal = 0.87
            tss_removal = 0.85
            tds_removal = 0.0
            energy = 0.30
            chem = 5.0
        elif norm_name == "hydrocyclone":
            # Fast primary de-oiling
            oil_removal = 0.70
            turb_removal = 0.40
            tss_removal = 0.45
            tds_removal = 0.0
            energy = 0.20
            chem = 0.0
        elif norm_name in ["desalination", "ro", "membrane"]:
            # High TDS and ion rejection
            oil_removal = 0.95
            turb_removal = 0.99
            tss_removal = 0.99
            tds_removal = 0.90
            energy = 2.80
            chem = 25.0
        elif norm_name == "bypass":
            oil_removal = 0.0
            turb_removal = 0.0
            tss_removal = 0.0
            tds_removal = 0.0
            energy = 0.0
            chem = 0.0
        else:
            # ISSUE-05: Unknown treatment modules must never receive fabricated default efficiency
            oil_removal = 0.0
            turb_removal = 0.0
            tss_removal = 0.0
            tds_removal = 0.0
            energy = 0.0
            chem = 0.0
            warnings.append(f"Module '{module_name}' is not recognized in the treatment catalog. No removal efficiency assumed.")

        outlet_oil = round(inlet_oil * (1.0 - oil_removal), 2)
        outlet_turb = round(inlet_turb * (1.0 - turb_removal), 2)
        outlet_tss = round(inlet_tss * (1.0 - tss_removal), 2)
        outlet_tds = round(inlet_tds * (1.0 - tds_removal), 2)

        outlet = WaterQuality(
            ph=inlet_ph,
            oil_mg_l=outlet_oil,
            turbidity_ntu=outlet_turb,
            tss_mg_l=outlet_tss,
            tds_mg_l=outlet_tds,
            temperature_c=inlet.temperature_c,
            ec_ms_cm=inlet.ec_ms_cm
        )

        efficiency = {
            "oil_removal_pct": round(oil_removal * 100.0, 2),
            "turbidity_removal_pct": round(turb_removal * 100.0, 2),
            "tss_removal_pct": round(tss_removal * 100.0, 2),
            "tds_removal_pct": round(tds_removal * 100.0, 2),
        }

        uncertainty = {
            "oil_std_dev_mg_l": 2.5 if oil_removal > 0 else 0.0,
            "turbidity_std_dev_ntu": 1.8 if turb_removal > 0 else 0.0
        }

        return ModulePrediction(
            module_name=module_name,
            predicted_outlet_quality=outlet,
            efficiency=efficiency,
            uncertainty=uncertainty,
            energy_estimate_kwh_m3=energy,
            chemical_estimate_mg_l=chem,
            warnings=warnings,
            model_version=self.model_version,
            is_synthetic=True
        )
