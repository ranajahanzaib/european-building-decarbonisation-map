"""Validate and aggregate PLANtoACT V2.0.0 pilot summary files.

Outputs only pilot-region aggregates derived from the source's recommended
summary-final.csv files. No national or building-level downscaling occurs.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
from typing import Any


REGIONS = {
    "deu": {
        "pilot_region_id": "oberland-de",
        "name": "Oberland",
        "country": "Germany",
    },
    "fra": {
        "pilot_region_id": "auvergne-rhone-alpes-fr",
        "name": "Auvergne-Rhône-Alpes",
        "country": "France",
    },
    "ita": {
        "pilot_region_id": "lombardia-it",
        "name": "Lombardia",
        "country": "Italy",
    },
    "por": {
        "pilot_region_id": "porto-metropolitan-area-pt",
        "name": "Porto Metropolitan Area",
        "country": "Portugal",
    },
    "rou": {
        "pilot_region_id": "alba-county-ro",
        "name": "Alba County",
        "country": "Romania",
    },
}

NUMERIC_FIELDS = (
    "building_count",
    "floor_area_m2",
    "floor_area_heat_m2",
    "floor_area_cool_m2",
    "fec_sh_kWh_m2",
    "fec_dhw_kWh_m2",
    "fec_sc_kWh_m2",
    "total_fec_heating_GWh",
    "total_fec_cooling_GWh",
    "total_fec_GWh",
)
ADDITIVE_FIELDS = (
    "building_count",
    "floor_area_m2",
    "floor_area_heat_m2",
    "floor_area_cool_m2",
    "total_fec_heating_GWh",
    "total_fec_cooling_GWh",
    "total_fec_GWh",
)
REQUIRED_FIELDS = {"type", "epoch", *NUMERIC_FIELDS}
RECORD_ID = "22671729"


class ValidationError(ValueError):
    """Raised when a source summary is incomplete or inconsistent."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _calibration_method(readme: str) -> str:
    match = re.search(r"considered the `([^`]+)` methodology to be the most accurate", readme)
    if not match:
        raise ValidationError("Could not identify the selected calibration method in README-Data.md")
    return match.group(1)


def _number(value: str, field: str, row_index: int) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"Row {row_index}: {field} is not numeric") from exc
    if not math.isfinite(number) or number < 0:
        raise ValidationError(f"Row {row_index}: {field} must be finite and non-negative")
    return number


def _read_region(root: Path, code: str, manifest_members: dict[tuple[str, str], dict[str, Any]]) -> dict[str, Any]:
    if code not in REGIONS:
        raise ValidationError(f"Unsupported pilot code: {code}")
    base = root / code
    summary_path = base / "summary-final.csv"
    readme_path = base / "README-Data.md"
    for path in (summary_path, readme_path):
        if not path.is_file():
            raise ValidationError(f"Missing bounded source file: {path}")

    hashes = {}
    for filename, path in (("summary-final.csv", summary_path), ("README-Data.md", readme_path)):
        manifest_item = manifest_members.get((code, filename))
        if not manifest_item or _sha256(path) != manifest_item.get("sha256"):
            raise ValidationError(f"Source member is not verified by ingestion manifest: {path}")
        hashes[filename] = manifest_item["sha256"]

    readme = readme_path.read_text(encoding="utf-8")
    calibration = _calibration_method(readme)
    rows: list[dict[str, Any]] = []
    with summary_path.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames or not REQUIRED_FIELDS.issubset(reader.fieldnames):
            raise ValidationError(f"Unexpected PLANtoACT summary schema for {code}: {reader.fieldnames}")
        for row_index, row in enumerate(reader, start=2):
            if not row.get("type") or not row.get("epoch"):
                raise ValidationError(f"Row {row_index}: missing building type or epoch")
            parsed = {"type": row["type"], "epoch": row["epoch"]}
            parsed.update({field: _number(row[field], field, row_index) for field in NUMERIC_FIELDS})
            expected_heating = (
                parsed["floor_area_heat_m2"]
                * (parsed["fec_sh_kWh_m2"] + parsed["fec_dhw_kWh_m2"])
                / 1_000_000
            )
            expected_cooling = parsed["floor_area_cool_m2"] * parsed["fec_sc_kWh_m2"] / 1_000_000
            if not math.isclose(parsed["total_fec_heating_GWh"], expected_heating, rel_tol=1e-6, abs_tol=1e-7):
                raise ValidationError(f"Row {row_index}: heating plus DHW does not reconcile to area × intensity")
            if not math.isclose(parsed["total_fec_cooling_GWh"], expected_cooling, rel_tol=1e-6, abs_tol=1e-7):
                raise ValidationError(f"Row {row_index}: cooling does not reconcile to area × intensity")
            calculated_total = parsed["total_fec_heating_GWh"] + parsed["total_fec_cooling_GWh"]
            if not math.isclose(parsed["total_fec_GWh"], calculated_total, rel_tol=1e-7, abs_tol=1e-7):
                raise ValidationError(f"Row {row_index}: total FEC does not reconcile to heating plus cooling")
            rows.append(parsed)

    keys = [(row["type"], row["epoch"]) for row in rows]
    if len(rows) != 28 or len(set(keys)) != len(keys):
        raise ValidationError(f"Expected 28 unique building type / construction epoch rows for {code}, got {len(rows)}")

    totals = {field: sum(row[field] for row in rows) for field in ADDITIVE_FIELDS}
    by_type: dict[str, dict[str, Any]] = {}
    by_epoch: dict[str, dict[str, Any]] = {}
    for dimension, group in (("type", by_type), ("epoch", by_epoch)):
        for value in sorted({row[dimension] for row in rows}):
            group[value] = {
                field: sum(row[field] for row in rows if row[dimension] == value)
                for field in ADDITIVE_FIELDS
            }

    return {
        **REGIONS[code],
        "source_region_code": code,
        "source_method": calibration,
        "source_rows": len(rows),
        "reference_period": "not specified in summary-final.csv",
        "reported_unit": "GWh",
        "evidence": "statistically_calibrated",
        "source_fields": list(ADDITIVE_FIELDS),
        "aggregation": "sum of source summary-final rows across type × construction epoch",
        "totals": totals,
        "by_type": by_type,
        "by_epoch": by_epoch,
        "source_member_sha256": hashes,
    }


def process(root: Path, manifest_path: Path, output_path: Path, regions: tuple[str, ...] = tuple(REGIONS)) -> dict[str, Any]:
    for code in regions:
        if code not in REGIONS:
            raise ValidationError(f"Unsupported pilot code: {code}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("source", {}).get("doi") != f"10.5281/zenodo.{RECORD_ID}":
        raise ValidationError("Ingestion manifest does not identify the expected PLANtoACT record")
    if manifest.get("source", {}).get("version") != "V2.0.0":
        raise ValidationError("Ingestion manifest is not PLANtoACT V2.0.0")
    if manifest.get("member_integrity") != "zip_crc32_verified":
        raise ValidationError("Source member CRC validation is missing")
    member_map = {(item["region"], item["filename"]): item for item in manifest.get("members", [])}
    pilots = [_read_region(root, code, member_map) for code in regions]
    result = {
        "dataset": "PLANtoACT Task 2.2: Building Stock Analysis Data",
        "release": "V2.0.0",
        "doi": f"10.5281/zenodo.{RECORD_ID}",
        "license": "ODbL-1.0",
        "license_url": "https://opendatacommons.org/licenses/odbl/1-0/",
        "attribution": "PLANtoACT Task 2.2, Eurac Research; Zenodo record 22671729, version V2.0.0",
        "geographic_resolution": "five documented pilot regions only",
        "data_kind": "pilot-region calibrated final energy consumption and building stock summary",
        "limitations": [
            "These rows are calibrated model outputs, not metered consumption or building-specific measurements.",
            "The selected residential calibration method differs by pilot and is recorded per region.",
            "Residential and service-sector results are combined in summary-final.csv.",
            "The CSV does not specify a reference period; this output does not add one.",
            "Source totals remain tied to the five PLANtoACT pilot regions and must not be extrapolated.",
            "Building counts may be fractional because source results are calibrated estimates.",
        ],
        "pilots": pilots,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=Path("datasets/raw/plantoact/v2.0.0"))
    parser.add_argument("--manifest", type=Path, default=Path("datasets/raw/plantoact/v2.0.0/ingestion-manifest.json"))
    parser.add_argument("--output", type=Path, default=Path("apps/web/public/data/plantoact-v2.0.0-pilot-summaries.json"))
    parser.add_argument("--regions", nargs="+", choices=tuple(REGIONS), default=list(REGIONS))
    args = parser.parse_args()
    result = process(args.raw, args.manifest, args.output, tuple(args.regions))
    print(f"Processed {len(result['pilots'])} PLANtoACT pilot summaries to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
