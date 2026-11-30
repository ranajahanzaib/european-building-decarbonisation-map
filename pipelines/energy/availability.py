"""Conservative access gate for PLANtoACT building-energy observations.

This module does not estimate energy. It only exposes a value when a future
ingestor supplies a record from the source release with its pilot and method
metadata intact.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
import math
from typing import Any


PILOT_REGIONS = frozenset(
    {
        "oberland-de",
        "auvergne-rhone-alpes-fr",
        "lombardia-it",
        "porto-metropolitan-area-pt",
        "alba-county-ro",
    }
)
PLAN_TO_ACT_RELEASE = "V2.0.0"


@dataclass(frozen=True)
class EnergyResult:
    status: str
    reason: str | None = None
    value: float | None = None
    unit: str | None = None
    metric: str | None = None
    evidence: str | None = None
    source_dataset: str | None = None
    source_release: str | None = None
    source_field: str | None = None
    pilot_region_id: str | None = None
    calibration_method: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def plan_to_act_energy(source_record: Mapping[str, Any] | None) -> EnergyResult:
    """Return source energy only for a complete, supported pilot record.

    Region membership must come from the ingested source partition, never from
    a client supplied country, coordinate, or requested region parameter.
    Spatial membership resolution must happen before this function is called.
    """

    if source_record is None:
        return EnergyResult(status="unavailable", reason="no_source_record")

    region = source_record.get("pilot_region_id")
    if region not in PILOT_REGIONS:
        return EnergyResult(
            status="unavailable",
            reason="outside_supported_pilot",
            pilot_region_id=region if isinstance(region, str) else None,
        )

    required = (
        "building_id",
        "metric",
        "value",
        "unit",
        "source_field",
        "calibration_method",
    )
    if any(source_record.get(key) in (None, "") for key in required):
        return EnergyResult(
            status="unavailable",
            reason="incomplete_source_provenance",
            pilot_region_id=region,
        )

    if source_record.get("source_dataset") != "PLANtoACT":
        return EnergyResult(
            status="unavailable",
            reason="unsupported_source_dataset",
            pilot_region_id=region,
        )
    if source_record.get("source_release") != PLAN_TO_ACT_RELEASE:
        return EnergyResult(
            status="unavailable",
            reason="unsupported_source_release",
            pilot_region_id=region,
        )

    raw_value = source_record.get("value")
    if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
        return EnergyResult(
            status="unavailable",
            reason="invalid_source_value",
            pilot_region_id=region,
        )
    value = float(raw_value)
    if not math.isfinite(value) or value < 0:
        return EnergyResult(
            status="unavailable",
            reason="invalid_source_value",
            pilot_region_id=region,
        )

    return EnergyResult(
        status="available",
        value=value,
        unit=str(source_record["unit"]),
        metric=str(source_record["metric"]),
        evidence="statistically_calibrated",
        source_dataset="PLANtoACT",
        source_release=PLAN_TO_ACT_RELEASE,
        source_field=str(source_record["source_field"]),
        pilot_region_id=region,
        calibration_method=str(source_record["calibration_method"]),
    )
