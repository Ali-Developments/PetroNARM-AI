from datetime import datetime, timezone
from app.domain.interfaces import ValidationService
from app.schemas.water import QualityFlag, ValidationResult, WaterSample


class DefaultValidationService:
    """Validates physical bounds, data freshness, and completeness of water samples."""

    def __init__(self, max_stale_seconds: int = 3600):
        self.max_stale_seconds = max_stale_seconds

    def validate_sample(self, sample: WaterSample) -> ValidationResult:
        warnings = []
        errors = []
        flag = QualityFlag.VALID

        # Check critical presence
        if sample.ph is None:
            errors.append("Missing critical measurement: pH.")
        elif sample.ph < 0.0 or sample.ph > 14.0:
            errors.append(f"Physical bound violation: pH {sample.ph} is outside range [0, 14].")

        if sample.oil_mg_l is None:
            errors.append("Missing critical measurement: oil_mg_l.")
        elif sample.oil_mg_l < 0.0:
            errors.append(f"Physical bound violation: negative oil content ({sample.oil_mg_l} mg/L).")

        if sample.tds_mg_l is not None and sample.tds_mg_l < 0.0:
            errors.append(f"Physical bound violation: negative TDS ({sample.tds_mg_l} mg/L).")

        if sample.turbidity_ntu is not None and sample.turbidity_ntu < 0.0:
            errors.append(f"Physical bound violation: negative turbidity ({sample.turbidity_ntu} NTU).")

        # Staleness check
        if sample.timestamp:
            sample_time = sample.timestamp
            if sample_time.tzinfo is None:
                sample_time = sample_time.replace(tzinfo=timezone.utc)
            now = datetime.now(timezone.utc)
            age = (now - sample_time).total_seconds()
            if age > self.max_stale_seconds:
                warnings.append(f"Sample data is stale (age: {int(age / 60)} minutes).")
                if flag == QualityFlag.VALID:
                    flag = QualityFlag.STALE

        # Determine overall quality flag
        if errors:
            flag = QualityFlag.INVALID
        elif warnings and flag == QualityFlag.VALID:
            flag = QualityFlag.SUSPECT

        is_valid = len(errors) == 0

        return ValidationResult(
            sample_id=sample.sample_id,
            quality_flag=flag,
            is_valid_for_inference=is_valid,
            warnings=warnings,
            errors=errors
        )
