"""Validate PLANtoACT GeoParquet geometries in bounded Arrow batches."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
from typing import Any

import pyarrow.parquet as parquet
import shapely


SUPPORTED_REGIONS = {"deu", "fra", "ita", "por", "rou"}
POLYGON_TYPE_IDS = {3: "Polygon", 6: "MultiPolygon"}
TYPE_NAMES = {
    0: "Point",
    1: "LineString",
    2: "LinearRing",
    3: "Polygon",
    4: "MultiPoint",
    5: "MultiLineString",
    6: "MultiPolygon",
    7: "GeometryCollection",
}


class GeometryValidationError(ValueError):
    """Raised when inspected provenance or GeoParquet metadata is incomplete."""


def _merge_bounds(current: list[float] | None, bounds: list[float]) -> list[float]:
    if current is None:
        return list(bounds)
    current[0] = min(current[0], bounds[0])
    current[1] = min(current[1], bounds[1])
    current[2] = max(current[2], bounds[2])
    current[3] = max(current[3], bounds[3])
    return current


def validate(
    raw_root: Path,
    inspection_path: Path,
    manifest_path: Path,
    output_path: Path,
    batch_size: int = 65_536,
) -> dict[str, Any]:
    if batch_size < 1:
        raise GeometryValidationError("Batch size must be a positive integer")
    inspection = json.loads(inspection_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if inspection.get("release") != "V2.0.0" or inspection.get("source_doi") != "10.5281/zenodo.22671729":
        raise GeometryValidationError("Inspection report does not identify PLANtoACT V2.0.0")
    if manifest.get("member_integrity") != "zip_crc32_verified":
        raise GeometryValidationError("ZIP member CRC verification is required before geometry validation")
    member_map = {
        (item["region"], item["filename"]): item
        for item in manifest.get("members", [])
        if item.get("filename", "").endswith(".parquet")
    }

    files: list[dict[str, Any]] = []
    for item in inspection.get("files", []):
        region = item.get("region")
        filename = item.get("filename")
        if region not in SUPPORTED_REGIONS or not isinstance(filename, str):
            raise GeometryValidationError(f"Unsupported source file in inspection report: {region}/{filename}")
        source_member = member_map.get((region, filename))
        if source_member is None or source_member.get("sha256") != item.get("sha256"):
            raise GeometryValidationError(f"Source hash does not match ingestion manifest: {region}/{filename}")

        geo = item.get("geo_metadata") or {}
        geometry_column = geo.get("primary_column")
        geometry_metadata = geo.get("columns", {}).get(geometry_column, {}) if geometry_column else {}
        crs = geometry_metadata.get("crs") or {}
        if (
            not geometry_column
            or geometry_metadata.get("encoding") != "WKB"
            or crs.get("id", {}).get("authority") != "EPSG"
            or str(crs.get("id", {}).get("code")) != "3035"
        ):
            raise GeometryValidationError(f"Expected WKB GeoParquet in EPSG:3035: {region}/{filename}")
        declared_bounds = geometry_metadata.get("bbox")
        if not isinstance(declared_bounds, list) or len(declared_bounds) != 4:
            raise GeometryValidationError(f"GeoParquet metadata has no 2D bbox: {region}/{filename}")

        path = raw_root / region / filename
        if not path.is_file():
            raise GeometryValidationError(f"Source Parquet is missing: {path}")
        source_file = parquet.ParquetFile(path)
        if source_file.metadata.num_rows != item.get("rows"):
            raise GeometryValidationError(f"Parquet row count changed since inspection: {region}/{filename}")
        if geometry_column not in source_file.schema_arrow.names:
            raise GeometryValidationError(f"Geometry column is missing: {region}/{filename}")

        counts: Counter[str] = Counter()
        invalid_reasons: Counter[str] = Counter()
        bounds: list[float] | None = None
        for batch in source_file.iter_batches(columns=[geometry_column], batch_size=batch_size):
            raw_geometries = batch.column(0).to_pylist()
            counts["rows"] += len(raw_geometries)
            counts["null"] += sum(value is None for value in raw_geometries)
            geometries = shapely.from_wkb(raw_geometries, on_invalid="raise")
            nonnull_indices = [index for index, value in enumerate(raw_geometries) if value is not None]
            if not nonnull_indices:
                continue
            valid = shapely.is_valid(geometries)
            empty = shapely.is_empty(geometries)
            type_ids = shapely.get_type_id(geometries)
            geometry_bounds = shapely.bounds(geometries)
            for index in nonnull_indices:
                counts["non_null"] += 1
                type_name = TYPE_NAMES.get(int(type_ids[index]), f"Unknown({int(type_ids[index])})")
                counts[f"type:{type_name}"] += 1
                if empty[index]:
                    counts["empty"] += 1
                if not valid[index]:
                    counts["invalid"] += 1
                    reason = shapely.is_valid_reason(geometries[index])
                    # Coordinates are unneeded for the summary and would make the report huge.
                    reason_category = str(reason).split("[", maxsplit=1)[0].strip()
                    invalid_reasons[reason_category or "Unspecified invalid geometry"] += 1
                if int(type_ids[index]) not in POLYGON_TYPE_IDS:
                    counts["non_polygon"] += 1
                current_bounds = geometry_bounds[index].tolist()
                if len(current_bounds) == 4 and all(math.isfinite(value) for value in current_bounds):
                    bounds = _merge_bounds(bounds, current_bounds)

        metadata_bounds_match = bool(
            bounds is not None
            and all(abs(observed - declared) <= 0.01 for observed, declared in zip(bounds, declared_bounds, strict=True))
        )
        row_count_matches = counts["rows"] == item["rows"]
        valid_file = (
            row_count_matches
            and counts["null"] == 0
            and counts["empty"] == 0
            and counts["invalid"] == 0
            and counts["non_polygon"] == 0
            and metadata_bounds_match
        )
        files.append({
            "region": region,
            "filename": filename,
            "sha256": item["sha256"],
            "rows": counts["rows"],
            "null_geometries": counts["null"],
            "empty_geometries": counts["empty"],
            "invalid_geometries": counts["invalid"],
            "non_polygon_geometries": counts["non_polygon"],
            "geometry_type_counts": {
                key.removeprefix("type:"): value
                for key, value in sorted(counts.items())
                if key.startswith("type:")
            },
            "invalid_reasons": dict(sorted(invalid_reasons.items())),
            "observed_bbox": bounds,
            "declared_bbox": declared_bounds,
            "metadata_bbox_matches_observed": metadata_bounds_match,
            "bbox_tolerance_m": 0.01,
            "row_count_matches_inspection": row_count_matches,
            "status": "passed" if valid_file else "issues_found",
        })

    result = {
        "dataset": "PLANtoACT Task 2.2: Building Stock Analysis Data",
        "release": "V2.0.0",
        "source_doi": "10.5281/zenodo.22671729",
        "archive_integrity": manifest.get("archive_integrity"),
        "validation": "feature_level_wkb_polygon_validity_and_bounds",
        "batch_size": batch_size,
        "files_checked": len(files),
        "files_passed": sum(item["status"] == "passed" for item in files),
        "files_with_issues": sum(item["status"] != "passed" for item in files),
        "files": files,
        "limitations": [
            "A valid polygon does not establish completeness, thematic accuracy, or correspondence to a pilot boundary.",
            "Global and local residential tables remain alternative methods and were not spatially matched.",
            "This check does not validate non-geometry building attributes or estimate energy at building level.",
        ],
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=Path("datasets/raw/plantoact/v2.0.0"))
    parser.add_argument("--inspection", type=Path, default=Path("datasets/processed/plantoact-v2.0.0-parquet-inspection.json"))
    parser.add_argument("--manifest", type=Path, default=Path("datasets/raw/plantoact/v2.0.0/ingestion-manifest.json"))
    parser.add_argument("--output", type=Path, default=Path("datasets/processed/plantoact-v2.0.0-geometry-validation.json"))
    parser.add_argument("--batch-size", type=int, default=65_536)
    args = parser.parse_args()
    result = validate(args.raw, args.inspection, args.manifest, args.output, args.batch_size)
    print(
        f"Validated WKB geometries in {result['files_checked']} files: "
        f"{result['files_passed']} passed, {result['files_with_issues']} need review. "
        f"Report: {args.output}"
    )
    return 0 if result["files_with_issues"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
