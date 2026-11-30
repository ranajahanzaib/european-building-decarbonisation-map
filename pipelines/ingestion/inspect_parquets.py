"""Audit PLANtoACT Parquet schemas and GeoParquet metadata without loading rows."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as parquet


SUPPORTED_REGIONS = {"deu", "fra", "ita", "por", "rou"}


class InspectionError(ValueError):
    """Raised when source files or their provenance are incomplete."""


def _stat_value(value: Any) -> Any:
    if isinstance(value, bytes):
        try:
            return value.decode("utf-8")
        except UnicodeDecodeError:
            return {"base64": base64.b64encode(value).decode("ascii")}
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inspect(raw_root: Path, manifest_path: Path, output_path: Path) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("source", {}).get("doi") != "10.5281/zenodo.22671729":
        raise InspectionError("Manifest does not identify PLANtoACT V2.0.0")
    if manifest.get("source", {}).get("version") != "V2.0.0":
        raise InspectionError("Unsupported PLANtoACT release")
    if manifest.get("member_integrity") != "zip_crc32_verified":
        raise InspectionError("ZIP member CRC verification is required before inspection")

    member_map = {
        (entry["region"], entry["filename"]): entry
        for entry in manifest.get("members", [])
        if entry.get("filename", "").endswith(".parquet")
    }
    if not member_map:
        raise InspectionError("The verified manifest contains no Parquet files")

    files: list[dict[str, Any]] = []
    for (region, filename), entry in sorted(member_map.items()):
        if region not in SUPPORTED_REGIONS:
            raise InspectionError(f"Unsupported source region in manifest: {region}")
        path = raw_root / region / filename
        if not path.is_file():
            raise InspectionError(f"Manifest source file is missing: {path}")
        expected_hash = entry.get("sha256")
        actual_hash = _sha256(path)
        if not expected_hash or actual_hash != expected_hash:
            raise InspectionError(f"Parquet SHA-256 does not match the ingestion manifest: {path}")

        parquet_file = parquet.ParquetFile(path)
        metadata = parquet_file.metadata
        arrow_schema = parquet_file.schema_arrow
        raw_metadata = arrow_schema.metadata or {}
        geo_metadata = raw_metadata.get(b"geo")
        geo: Any = None
        if geo_metadata:
            try:
                geo = json.loads(geo_metadata.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise InspectionError(f"Malformed GeoParquet metadata in {path}") from exc

        columns = []
        for column_index, field in enumerate(arrow_schema):
            column_info: dict[str, Any] = {
                "name": field.name,
                "type": str(field.type),
                "nullable": field.nullable,
            }
            is_binary = (
                pa.types.is_binary(field.type)
                or pa.types.is_large_binary(field.type)
                or pa.types.is_fixed_size_binary(field.type)
            )
            if not is_binary:
                row_group_stats = []
                for group_index in range(metadata.num_row_groups):
                    stats = metadata.row_group(group_index).column(column_index).statistics
                    if stats is None:
                        continue
                    item: dict[str, Any] = {"null_count": stats.null_count}
                    if stats.has_min_max:
                        item["min"] = _stat_value(stats.min)
                        item["max"] = _stat_value(stats.max)
                    row_group_stats.append(item)
                if row_group_stats:
                    column_info["row_group_statistics"] = row_group_stats
            columns.append(column_info)

        files.append(
            {
                "region": region,
                "filename": filename,
                "sha256": actual_hash,
                "bytes": path.stat().st_size,
                "rows": metadata.num_rows,
                "row_groups": metadata.num_row_groups,
                "columns": columns,
                "geo_metadata": geo,
                "parquet_created_by": metadata.created_by,
            }
        )

    result = {
        "dataset": "PLANtoACT Task 2.2: Building Stock Analysis Data",
        "release": "V2.0.0",
        "source_doi": "10.5281/zenodo.22671729",
        "archive_integrity": manifest.get("archive_integrity"),
        "inspection": "parquet_metadata_only_no_rows_loaded",
        "files": files,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=Path("datasets/raw/plantoact/v2.0.0"))
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("datasets/raw/plantoact/v2.0.0/ingestion-manifest.json"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("datasets/processed/plantoact-v2.0.0-parquet-inspection.json"),
    )
    args = parser.parse_args()
    result = inspect(args.raw, args.manifest, args.output)
    print(f"Inspected {len(result['files'])} verified PLANtoACT Parquet files; wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
