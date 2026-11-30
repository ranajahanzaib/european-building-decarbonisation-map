"""Publish a small, source-derived catalog for inspected PLANtoACT stock tables."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


REGIONS = {
    "deu": ("oberland-de", "Oberland", "Germany"),
    "fra": ("aura-fr", "Auvergne-Rhône-Alpes", "France"),
    "ita": ("lombardia-it", "Lombardia", "Italy"),
    "por": ("porto-pt", "Porto Metropolitan Area", "Portugal"),
    "rou": ("alba-ro", "Alba County", "Romania"),
}
EXPECTED_FILES = ("global_buildings.parquet", "local_buildings.parquet", "service_buildings.parquet")
LOCAL_NOT_PUBLISHED = {
    "por": "The regional source notes describe a global JRC residential inventory and no local 3D building model.",
    "rou": "The regional source notes describe a global JRC residential inventory and no local 3D building model or local census grid.",
}
ATTRIBUTE_FIELDS = (
    "height",
    "floors",
    "area",
    "area_m2",
    "floor_area_m2",
    "occupation",
    "occupation_adj",
    "occupation_floor_area_m2",
)


class CatalogError(ValueError):
    """Raised when inspection and archive provenance do not agree."""


def build_catalog(
    inspection_path: Path,
    manifest_path: Path,
    geometry_validation_path: Path | None = None,
) -> dict[str, Any]:
    inspection = json.loads(inspection_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    source = manifest.get("source", {})
    if inspection.get("release") != "V2.0.0" or source.get("version") != "V2.0.0":
        raise CatalogError("Inspection and archive must both identify PLANtoACT V2.0.0")
    if inspection.get("source_doi") != "10.5281/zenodo.22671729":
        raise CatalogError("Inspection report does not identify PLANtoACT Zenodo record 22671729")
    if manifest.get("archive_integrity") != "full_archive_md5_verified":
        raise CatalogError("A verified full archive is required to publish the stock catalog")
    if manifest.get("member_integrity") != "zip_crc32_verified":
        raise CatalogError("ZIP member CRC verification is required to publish the stock catalog")

    manifest_members = {
        (entry.get("region"), entry.get("filename")): entry
        for entry in manifest.get("members", [])
    }
    inspected = {
        (entry.get("region"), entry.get("filename")): entry
        for entry in inspection.get("files", [])
    }
    if not inspected:
        raise CatalogError("The Parquet inspection report contains no files")

    geometry_checks: dict[tuple[str, str], dict[str, Any]] = {}
    geometry_validation: dict[str, Any] = {"status": "not_run"}
    geometry_limit = "Feature-level geometry checks have not been run. Exact pilot-boundary membership and spatial matching remain unassessed."
    if geometry_validation_path is not None:
        validation = json.loads(geometry_validation_path.read_text(encoding="utf-8"))
        if (
            validation.get("release") != "V2.0.0"
            or validation.get("source_doi") != "10.5281/zenodo.22671729"
            or validation.get("archive_integrity") != "full_archive_md5_verified"
            or validation.get("validation") != "feature_level_wkb_polygon_validity_and_bounds"
        ):
            raise CatalogError("Geometry validation report does not match the verified PLANtoACT source")
        geometry_checks = {
            (entry.get("region"), entry.get("filename")): entry
            for entry in validation.get("files", [])
        }
        if set(geometry_checks) != set(inspected):
            raise CatalogError("Geometry validation file coverage differs from the Parquet inspection")
        for key, entry in geometry_checks.items():
            inspected_entry = inspected[key]
            if entry.get("sha256") != inspected_entry.get("sha256") or entry.get("rows") != inspected_entry.get("rows"):
                raise CatalogError(f"Geometry validation source does not match inspection: {key[0]}/{key[1]}")
        geometry_validation = {
            "status": "passed" if validation.get("files_with_issues") == 0 else "issues_found",
            "files_checked": validation.get("files_checked"),
            "files_passed": validation.get("files_passed"),
            "files_with_issues": validation.get("files_with_issues"),
            "report": "datasets/processed/plantoact-v2.0.0-geometry-validation.json",
        }
        if geometry_validation["status"] == "passed":
            geometry_limit = (
                f"Feature-level geometry checks passed for {validation['files_passed']} tables. "
                "Exact pilot-boundary membership and spatial matching remain unassessed."
            )
        else:
            problem_files = [item for item in validation.get("files", []) if item.get("status") != "passed"]
            problem_notes = [
                f"{item.get('invalid_geometries', 0):,} invalid geometries in "
                f"{REGIONS.get(item.get('region'), (None, item.get('region'), None))[1]} "
                f"({item.get('region')}) {item.get('filename')}"
                for item in problem_files
            ]
            geometry_limit = (
                f"Feature-level geometry checks passed for {validation.get('files_passed', 0)} of "
                f"{validation.get('files_checked', 0)} tables; "
                f"{' and '.join(problem_notes) or 'source issues were found'}. "
                "Source geometries are not repaired. Exact pilot-boundary membership and spatial matching remain unassessed."
            )

    regions: list[dict[str, Any]] = []
    for code, (region_id, name, country) in REGIONS.items():
        datasets: list[dict[str, Any]] = []
        for filename in EXPECTED_FILES:
            file = inspected.get((code, filename))
            if file is None:
                if filename == "local_buildings.parquet" and code in LOCAL_NOT_PUBLISHED:
                    datasets.append({
                        "filename": filename,
                        "role": "residential_local_alternative",
                        "available": False,
                        "reason": LOCAL_NOT_PUBLISHED[code],
                    })
                    continue
                if filename == "local_buildings.parquet":
                    continue
                raise CatalogError(f"Required source table is missing: {code}/{filename}")

            member = manifest_members.get((code, filename))
            if member is None or member.get("sha256") != file.get("sha256"):
                raise CatalogError(f"Inspection and archive digests do not match: {code}/{filename}")
            fields = [column["name"] for column in file.get("columns", [])]
            geo = file.get("geo_metadata") or {}
            primary = geo.get("primary_column")
            geometry = geo.get("columns", {}).get(primary, {}) if primary else {}
            crs = geometry.get("crs") or {}
            if not primary or geometry.get("encoding") != "WKB" or crs.get("id", {}).get("code") != 3035:
                raise CatalogError(f"Unexpected GeoParquet CRS or geometry encoding: {code}/{filename}")

            role = {
                "global_buildings.parquet": "residential_global_method",
                "local_buildings.parquet": "residential_local_method",
                "service_buildings.parquet": "service_sector",
            }[filename]
            datasets.append({
                "filename": filename,
                "role": role,
                "available": True,
                "source_records": file["rows"],
                "source_bytes": file["bytes"],
                "sha256": file["sha256"],
                "geometry": {
                    "column": primary,
                    "encoding": geometry["encoding"],
                    "crs": crs.get("name"),
                    "epsg": crs["id"]["code"],
                    "bbox": geometry.get("bbox"),
                },
                "attributes": [field for field in ATTRIBUTE_FIELDS if field in fields],
                "classification_fields": {
                    "building_type": [field for field in fields if field == "type" or field.startswith("type_") or field == "subtype"],
                    "construction_period": [field for field in fields if field == "epoch" or field.startswith("epoch_")],
                },
                "columns": fields,
                "geometry_validation": (
                    {
                        key: geometry_checks[(code, filename)][key]
                        for key in (
                            "status",
                            "null_geometries",
                            "empty_geometries",
                            "invalid_geometries",
                            "non_polygon_geometries",
                            "geometry_type_counts",
                            "invalid_reasons",
                            "observed_bbox",
                            "metadata_bbox_matches_observed",
                            "bbox_tolerance_m",
                        )
                    }
                    if (code, filename) in geometry_checks
                    else {"status": "not_run"}
                ),
            })

        regions.append({
            "pilot_region_id": region_id,
            "source_region_code": code,
            "name": name,
            "country": country,
            "datasets": datasets,
        })

    available_tables = sum(
        dataset["available"]
        for region in regions
        for dataset in region["datasets"]
    )
    return {
        "dataset": "PLANtoACT Task 2.2: Building Stock Analysis Data",
        "release": "V2.0.0",
        "doi": "10.5281/zenodo.22671729",
        "license": "ODbL-1.0",
        "source_archive_bytes": source.get("size"),
        "archive_integrity": manifest["archive_integrity"],
        "member_integrity": manifest["member_integrity"],
        "inspection": "parquet_metadata_and_source_record_counts",
        "geometry_validation": geometry_validation,
        "source_tables_available": available_tables,
        "source_table_slots": sum(len(region["datasets"]) for region in regions),
        "limitations": [
            "Record counts are table rows, not verified counts of unique physical buildings.",
            "Global and local residential tables are alternative source methodologies and must not be added together.",
            "Service-sector rows are a separate source table; cross-table physical-building deduplication has not been assessed.",
            "These tables contain building-stock attributes, not building-specific energy estimates.",
            geometry_limit,
            "No individual geometries are included in the web application by this catalog.",
        ],
        "regions": regions,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--inspection",
        type=Path,
        default=Path("datasets/processed/plantoact-v2.0.0-parquet-inspection.json"),
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("datasets/raw/plantoact/v2.0.0/ingestion-manifest.json"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("apps/web/public/data/plantoact-v2.0.0-building-stock-catalog.json"),
    )
    parser.add_argument("--geometry-validation", type=Path)
    args = parser.parse_args()
    result = build_catalog(args.inspection, args.manifest, args.geometry_validation)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    total_tables = result["source_tables_available"]
    unavailable_slots = result["source_table_slots"] - total_tables
    total_records = sum(
        dataset.get("source_records", 0)
        for region in result["regions"]
        for dataset in region["datasets"]
    )
    print(
        f"Published metadata for {total_tables} available source tables, "
        f"{unavailable_slots} unpublished table slots, and {total_records:,} source rows to {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
