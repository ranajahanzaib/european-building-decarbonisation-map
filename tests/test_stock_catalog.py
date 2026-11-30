from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

import pyarrow as pa
import pyarrow.parquet as parquet
import shapely
from shapely.geometry import Polygon

from pipelines.ingestion.publish_inventory_catalog import build_catalog
from pipelines.ingestion.validate_plantoact_geometries import validate


def geo_metadata(bbox: list[float]) -> dict[str, object]:
    return {
        "primary_column": "geometry",
        "columns": {
            "geometry": {
                "encoding": "WKB",
                "crs": {"id": {"authority": "EPSG", "code": 3035}},
                "bbox": bbox,
            }
        },
    }


class StockCatalogTests(unittest.TestCase):
    def test_catalog_counts_available_tables_and_marks_unpublished_slots(self) -> None:
        regions = {"deu", "fra", "ita", "por", "rou"}
        files: list[dict[str, object]] = []
        members: list[dict[str, object]] = []
        for region in sorted(regions):
            for filename in ("global_buildings.parquet", "service_buildings.parquet"):
                entry = {
                    "region": region,
                    "filename": filename,
                    "sha256": "a" * 64,
                    "rows": 10,
                    "bytes": 100,
                    "columns": [
                        {"name": "unique_id"},
                        {"name": "type_moderate"},
                        {"name": "epoch_moderate"},
                        {"name": "floor_area_m2"},
                        {"name": "geometry"},
                    ],
                    "geo_metadata": geo_metadata([0, 0, 10, 10]),
                }
                files.append(entry)
                members.append({"region": region, "filename": filename, "sha256": "a" * 64})
            if region in {"deu", "fra", "ita"}:
                entry = {
                    "region": region,
                    "filename": "local_buildings.parquet",
                    "sha256": "b" * 64,
                    "rows": 7,
                    "bytes": 70,
                    "columns": [{"name": "type"}, {"name": "epoch"}, {"name": "geometry"}],
                    "geo_metadata": geo_metadata([0, 0, 10, 10]),
                }
                files.append(entry)
                members.append({"region": region, "filename": "local_buildings.parquet", "sha256": "b" * 64})

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            inspection_path = root / "inspection.json"
            manifest_path = root / "manifest.json"
            inspection_path.write_text(
                json.dumps({"release": "V2.0.0", "source_doi": "10.5281/zenodo.22671729", "files": files}),
                encoding="utf-8",
            )
            manifest_path.write_text(json.dumps({
                "source": {"version": "V2.0.0", "doi": "10.5281/zenodo.22671729", "size": 1000},
                "archive_integrity": "full_archive_md5_verified",
                "member_integrity": "zip_crc32_verified",
                "members": members,
            }), encoding="utf-8")

            result = build_catalog(inspection_path, manifest_path)

        self.assertEqual(result["source_tables_available"], 13)
        self.assertEqual(result["source_table_slots"], 15)
        self.assertEqual(result["geometry_validation"]["status"], "not_run")
        portugal = next(region for region in result["regions"] if region["source_region_code"] == "por")
        local = next(table for table in portugal["datasets"] if table["role"] == "residential_local_alternative")
        self.assertFalse(local["available"])

    def test_geometry_validation_reports_invalid_source_without_repair(self) -> None:
        valid = Polygon([(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)])
        invalid = Polygon([(10, 0), (20, 10), (20, 0), (10, 10), (10, 0)])
        payload = pa.array([shapely.to_wkb(valid), shapely.to_wkb(invalid)], type=pa.binary())
        metadata = {b"geo": json.dumps(geo_metadata([0, 0, 20, 10])).encode("utf-8")}

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            raw = root / "raw"
            (raw / "deu").mkdir(parents=True)
            parquet_path = raw / "deu" / "global_buildings.parquet"
            table = pa.Table.from_arrays([payload], names=["geometry"]).replace_schema_metadata(metadata)
            parquet.write_table(table, parquet_path)
            inspection_path = root / "inspection.json"
            manifest_path = root / "manifest.json"
            output_path = root / "report.json"
            source_file = {
                "region": "deu",
                "filename": "global_buildings.parquet",
                "sha256": "c" * 64,
                "rows": 2,
                "geo_metadata": geo_metadata([0, 0, 20, 10]),
            }
            inspection_path.write_text(json.dumps({
                "release": "V2.0.0",
                "source_doi": "10.5281/zenodo.22671729",
                "files": [source_file],
            }), encoding="utf-8")
            manifest_path.write_text(json.dumps({
                "member_integrity": "zip_crc32_verified",
                "archive_integrity": "full_archive_md5_verified",
                "members": [{
                    "region": "deu",
                    "filename": "global_buildings.parquet",
                    "sha256": "c" * 64,
                }],
            }), encoding="utf-8")

            result = validate(raw, inspection_path, manifest_path, output_path, batch_size=1)

            self.assertEqual(result["files_checked"], 1)
            self.assertEqual(result["files_with_issues"], 1)
            self.assertEqual(result["files"][0]["invalid_geometries"], 1)
            self.assertEqual(result["files"][0]["rows"], 2)
            written = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(written["files"][0]["status"], "issues_found")


if __name__ == "__main__":
    unittest.main()
