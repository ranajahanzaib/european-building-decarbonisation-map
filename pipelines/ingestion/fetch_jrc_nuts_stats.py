"""Fetch JRC DBSM R2025 building-stock statistics for four pilot regions.

This adapter uses the official JRC Digital Building Stock Model statistics API.
It does not fetch building geometries or infer statistics for Oberland, whose
PLANtoACT pilot boundary is not represented by one verified NUTS identifier.
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


API = "https://digital-building-stock-model.service.ec.europa.eu/stats/nuts"
DATASET_URL = "https://data.jrc.ec.europa.eu/dataset/a601a4a8-9289-4fc4-983a-25d54f957f3a"
USER_AGENT = "EuropeanBuildingStockCarbonAtlas/0.1 (reproducible research ingestion)"
REGIONS = (
    {"pilot_region_id": "auvergne-rhone-alpes-fr", "pilot_name": "Auvergne-Rhône-Alpes", "country_code": "FR", "nuts_id": "FRK", "nuts_level": 1},
    {"pilot_region_id": "lombardia-it", "pilot_name": "Lombardia", "country_code": "IT", "nuts_id": "ITC4", "nuts_level": 2},
    {"pilot_region_id": "porto-metropolitan-area-pt", "pilot_name": "Porto Metropolitan Area", "country_code": "PT", "nuts_id": "PT11A", "nuts_level": 3},
    {"pilot_region_id": "alba-county-ro", "pilot_name": "Alba County", "country_code": "RO", "nuts_id": "RO121", "nuts_level": 3},
)
NUMERIC_FIELDS = (
    "admin_area_m2",
    "total_building_area_m2",
    "avg_building_area_m2",
    "median_building_area_m2",
    "min_building_area_m2",
    "max_building_area_m2",
    "building_count",
    "density_building_by_admin",
)


class SourceError(RuntimeError):
    """Raised for an unavailable or inconsistent JRC API response."""


def fetch_region(region: dict[str, Any], timeout: int = 45) -> dict[str, Any]:
    query = urllib.parse.urlencode(
        {"country_code": region["country_code"], "nuts_id": region["nuts_id"]}
    )
    request = urllib.request.Request(
        f"{API}?{query}", headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                raise SourceError(f"JRC API returned HTTP {response.status} for {region['nuts_id']}")
            payload = response.read(2 * 1024 * 1024 + 1)
    except (TimeoutError, urllib.error.URLError) as exc:
        raise SourceError(f"Unable to retrieve JRC statistics for {region['nuts_id']}: {exc}") from exc
    if len(payload) > 2 * 1024 * 1024:
        raise SourceError("JRC statistics response exceeded the 2 MiB safety limit")
    try:
        result = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SourceError(f"JRC returned invalid JSON for {region['nuts_id']}") from exc
    if not isinstance(result, dict):
        raise SourceError(f"JRC returned an unexpected response for {region['nuts_id']}")
    if result.get("nuts_id") != region["nuts_id"] or result.get("cntr_code") != region["country_code"]:
        raise SourceError(f"JRC response identity did not match requested region {region['nuts_id']}")
    if result.get("nuts_level") != region["nuts_level"]:
        raise SourceError(f"JRC response NUTS level changed for {region['nuts_id']}")
    for field in NUMERIC_FIELDS:
        value = result.get(field)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise SourceError(f"JRC response has an invalid {field} for {region['nuts_id']}")
    if not isinstance(result.get("calc_timestamp"), str):
        raise SourceError(f"JRC response is missing its calculation timestamp for {region['nuts_id']}")
    return result


def build_dataset() -> dict[str, Any]:
    regions: list[dict[str, Any]] = []
    for region in REGIONS:
        source = fetch_region(region)
        regions.append(
            {
                **region,
                "source_name": source.get("nuts_name"),
                "source_statistics": {field: source[field] for field in NUMERIC_FIELDS},
                "source_calculated_at": source["calc_timestamp"],
                "evidence": "source_reported",
            }
        )
    return {
        "dataset": "JRC Digital Building Stock Model R2025",
        "source_url": DATASET_URL,
        "api_url": API,
        "license": "ODbL-1.0",
        "attribution": "European Commission Joint Research Centre, Digital Building Stock Model R2025",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "geographic_resolution": "NUTS region as recorded in the source API; pilot-boundary equivalence is not independently asserted",
        "metrics": {
            "building_count": {"label": "Building count", "unit": "buildings", "definition": "Source-reported count of building records in the NUTS region."},
            "total_building_area_m2": {"label": "Total building area", "unit": "m²", "definition": "Source-reported sum of building footprint area."},
            "avg_building_area_m2": {"label": "Mean building footprint area", "unit": "m²", "definition": "Source-reported mean footprint area."},
            "median_building_area_m2": {"label": "Median building footprint area", "unit": "m²", "definition": "Source-reported median footprint area."},
            "admin_area_m2": {"label": "Administrative area", "unit": "m²", "definition": "Area of the source NUTS administrative region."},
            "density_building_by_admin": {"label": "Footprint area share", "unit": "ratio", "definition": "Source-reported total building footprint area divided by administrative area."},
        },
        "limitations": [
            "These are regional aggregates and do not describe individual buildings.",
            "The four NUTS geographies do not share the same statistical level.",
            "The Oberland PLANtoACT pilot boundary has not been mapped to a verified NUTS geography and is omitted.",
            "Source API calculation timestamps are retained per region; they are not interpreted as observation years.",
            "No PLANtoACT energy estimate or building-level attribute is joined to these regional aggregates.",
        ],
        "regions": regions,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("apps/web/public/data/jrc-dbsm-r2025-pilot-region-stats.json"),
    )
    args = parser.parse_args()
    dataset = build_dataset()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(dataset, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Fetched JRC DBSM regional statistics for {len(dataset['regions'])} NUTS regions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
