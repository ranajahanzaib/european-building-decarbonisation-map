import csv
import fcntl
import hashlib
import io
import json
import re
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.energy.process_summary import process
from pipelines.ingestion.inspect_parquets import InspectionError, inspect
from pipelines.ingestion.extract_plantoact import (
    SourceError,
    _extract_member,
    _parse_directory,
    _request,
    download_archive,
    extract_full_archive,
)


HEADER = [
    "type", "epoch", "building_count", "floor_area_m2", "floor_area_heat_m2", "floor_area_cool_m2",
    "fec_sh_kWh_m2", "fec_dhw_kWh_m2", "fec_sc_kWh_m2", "total_fec_heating_GWh",
    "total_fec_cooling_GWh", "total_fec_GWh",
]


def tiny_zip() -> tuple[bytes, str, bytes]:
    content = b"source summary\n"
    buffer = io.BytesIO()
    member = "t2.2-building-stock/deu/summary-final.csv"
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(member, content)
    return buffer.getvalue(), member, content


class RangeArchiveTests(unittest.TestCase):
    def test_download_lock_prevents_concurrent_writers(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "archive.zip"
            lock_path = output.with_name(output.name + ".download.lock")
            with lock_path.open("a", encoding="utf-8") as lock_file:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                with self.assertRaisesRegex(SourceError, "already active"):
                    download_archive(output)

    def test_metadata_request_does_not_require_content_range(self):
        class Response:
            status = 200
            headers = {}

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

            def read(self):
                return b"metadata"

        with patch("pipelines.ingestion.extract_plantoact.urllib.request.urlopen", return_value=Response()):
            payload, _ = _request("https://zenodo.test/record")
        self.assertEqual(payload, b"metadata")

    def test_parallel_archive_download_assembles_and_verifies_ranges(self):
        content = b"archive fixture" * (1024 * 1024 // len(b"archive fixture") + 1)
        content = content[: 1024 * 1024]
        expected_md5 = hashlib.md5(content).hexdigest()
        source = {
            "size": len(content),
            "checksum": f"md5:{expected_md5}",
            "content_url": "https://zenodo.test/archive.zip",
        }

        class Response:
            status = 206

            def __init__(self, start, end):
                self.headers = {"Content-Range": f"bytes {start}-{end}/{len(content)}"}
                self._payload = content[start : end + 1]

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

            def read(self, _size=-1):
                if not self._payload:
                    return b""
                chunk, self._payload = self._payload[:65536], self._payload[65536:]
                return chunk

        def open_range(request, timeout):
            self.assertEqual(timeout, 120)
            match = re.fullmatch(r"bytes=(\d+)-(\d+)", request.get_header("Range"))
            self.assertIsNotNone(match)
            return Response(*map(int, match.groups()))

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "archive.zip"
            with patch("pipelines.ingestion.extract_plantoact.discover_archive", return_value=source):
                with patch("pipelines.ingestion.extract_plantoact.urllib.request.urlopen", side_effect=open_range):
                    result = download_archive(output, workers=1, segment_size=1024 * 1024)
            self.assertEqual(output.read_bytes(), content)
            self.assertEqual(result["integrity"], "full_archive_md5_verified")

    def test_archive_checksum_failure_discards_bad_resume_parts(self):
        content = b"incorrect-source-checksum"
        source = {
            "size": len(content),
            "checksum": "md5:" + "0" * 32,
            "content_url": "https://zenodo.test/archive.zip",
        }

        class Response:
            status = 206

            def __init__(self, start, end):
                self.headers = {"Content-Range": f"bytes {start}-{end}/{len(content)}"}
                self.payload = content[start : end + 1]

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

            def read(self, _size=-1):
                payload, self.payload = self.payload, b""
                return payload

        def open_range(request, timeout):
            match = re.fullmatch(r"bytes=(\d+)-(\d+)", request.get_header("Range"))
            self.assertIsNotNone(match)
            return Response(*map(int, match.groups()))

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "archive.zip"
            with patch("pipelines.ingestion.extract_plantoact.discover_archive", return_value=source):
                with patch("pipelines.ingestion.extract_plantoact.urllib.request.urlopen", side_effect=open_range):
                    with self.assertRaisesRegex(SourceError, "MD5 mismatch"):
                        download_archive(output, workers=1, segment_size=1024 * 1024)
            self.assertFalse(output.with_name(output.name + ".parts").exists())

    def test_archive_download_enforces_five_gib_limit(self):
        source = {"size": 5 * 1024**3 + 1, "checksum": "md5:0", "content_url": "https://zenodo.test/archive.zip"}
        with tempfile.TemporaryDirectory() as tmp:
            with patch("pipelines.ingestion.extract_plantoact.discover_archive", return_value=source):
                with self.assertRaisesRegex(SourceError, "5 GiB download limit"):
                    download_archive(Path(tmp) / "unused")

    def test_verified_local_archive_extracts_members_and_records_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive_path = root / "source.zip"
            expected_files = (
                "README-Data.md",
                "global_buildings.parquet",
                "service_buildings.parquet",
                "summary-residential.csv",
                "summary-service.csv",
                "summary-final.csv",
            )
            with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                for filename in expected_files:
                    archive.writestr(f"t2.2-building-stock/deu/{filename}", b"verified fixture")
            checksum = hashlib.md5(archive_path.read_bytes()).hexdigest()
            source = {
                "doi": "10.5281/zenodo.22671729",
                "version": "V2.0.0",
                "size": archive_path.stat().st_size,
                "checksum": f"md5:{checksum}",
            }
            archive_path.with_name("archive-integrity.json").write_text(json.dumps({
                "source": source,
                "bytes": source["size"],
                "md5": checksum,
                "integrity": "full_archive_md5_verified",
            }), encoding="utf-8")

            manifest = extract_full_archive(archive_path, root / "extracted", ("deu",))
            self.assertEqual(len(manifest["members"]), len(expected_files))
            self.assertEqual(manifest["archive_integrity"], "full_archive_md5_verified")
            self.assertTrue((root / "extracted/deu/global_buildings.parquet").is_file())

    def test_local_archive_extraction_rejects_missing_full_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "source.zip"
            archive.write_bytes(b"not a verified archive")
            with self.assertRaisesRegex(SourceError, "integrity manifest is missing"):
                extract_full_archive(archive)

    def test_central_directory_and_member_range_extraction(self):
        archive, member, expected = tiny_zip()
        entries = _parse_directory(archive[-65536:], len(archive))
        entry = entries[member]

        def ranged_request(_url, byte_range=None, total_size=None):
            self.assertEqual(total_size, len(archive))
            start, end = byte_range
            return archive[start : end + 1], {"content-range": f"bytes {start}-{end}/{len(archive)}"}

        with patch("pipelines.ingestion.extract_plantoact._request", side_effect=ranged_request):
            self.assertEqual(_extract_member("https://zenodo.test/archive.zip", len(archive), entry), expected)

    def test_member_crc_mismatch_is_rejected(self):
        archive, member, _ = tiny_zip()
        entry = _parse_directory(archive[-65536:], len(archive))[member]
        entry["crc32"] = int(entry["crc32"]) ^ 1

        def ranged_request(_url, byte_range=None, total_size=None):
            start, end = byte_range
            return archive[start : end + 1], {"content-range": f"bytes {start}-{end}/{len(archive)}"}

        with patch("pipelines.ingestion.extract_plantoact._request", side_effect=ranged_request):
            with self.assertRaisesRegex(SourceError, "CRC32"):
                _extract_member("https://zenodo.test/archive.zip", len(archive), entry)


class RegionalSummaryTests(unittest.TestCase):
    def test_summaries_aggregate_only_source_rows_with_method_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "raw"
            region = root / "deu"
            region.mkdir(parents=True)
            summary = region / "summary-final.csv"
            with summary.open("w", newline="", encoding="utf-8") as output:
                writer = csv.DictWriter(output, fieldnames=HEADER)
                writer.writeheader()
                for building_type in ("Single-Family", "Multi-Family", "Apartment-Blocks", "Service Sector"):
                    for epoch in ("Before 1945", "1945-1969", "1970-1979", "1980-1989", "1990-1999", "2000-2010", "2011-2020"):
                        writer.writerow({
                            "type": building_type,
                            "epoch": epoch,
                            "building_count": 1.5,
                            "floor_area_m2": 100,
                            "floor_area_heat_m2": 80,
                            "floor_area_cool_m2": 20,
                            "fec_sh_kWh_m2": 100,
                            "fec_dhw_kWh_m2": 10,
                            "fec_sc_kWh_m2": 15,
                            "total_fec_heating_GWh": 0.0088,
                            "total_fec_cooling_GWh": 0.0003,
                            "total_fec_GWh": 0.0091,
                        })
            readme = region / "README-Data.md"
            readme.write_text("In the final results we considered the `JRC-Zensus` methodology to be the most accurate.", encoding="utf-8")
            members = []
            for filename in ("summary-final.csv", "README-Data.md"):
                content_hash = hashlib.sha256((region / filename).read_bytes()).hexdigest()
                members.append({"region": "deu", "filename": filename, "sha256": content_hash})
            manifest_path = root / "ingestion-manifest.json"
            manifest_path.write_text(json.dumps({
                "source": {"doi": "10.5281/zenodo.22671729", "version": "V2.0.0"},
                "member_integrity": "zip_crc32_verified",
                "members": members,
            }), encoding="utf-8")

            result = process(root, manifest_path, Path(tmp) / "pilot.json", ("deu",))
            pilot = result["pilots"][0]
            self.assertEqual(pilot["source_method"], "JRC-Zensus")
            self.assertEqual(pilot["source_rows"], 28)
            self.assertEqual(pilot["totals"]["building_count"], 42)
            self.assertAlmostEqual(pilot["totals"]["total_fec_GWh"], 0.2548)
            self.assertIn("reference period", " ".join(result["limitations"]).lower())

    def test_parquet_inspection_reads_verified_metadata_and_geo_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "raw"
            region = root / "deu"
            region.mkdir(parents=True)
            parquet_path = region / "global_buildings.parquet"
            table = pa.table({"building_id": ["b1", "b2"], "height_m": [8.2, 12.0]})
            geo = {"version": "1.1.0", "primary_column": "geometry", "columns": {}}
            pq.write_table(table.replace_schema_metadata({b"geo": json.dumps(geo).encode()}), parquet_path)
            digest = hashlib.sha256(parquet_path.read_bytes()).hexdigest()
            manifest_path = root / "ingestion-manifest.json"
            manifest_path.write_text(json.dumps({
                "source": {"doi": "10.5281/zenodo.22671729", "version": "V2.0.0"},
                "member_integrity": "zip_crc32_verified",
                "members": [{
                    "region": "deu",
                    "filename": parquet_path.name,
                    "sha256": digest,
                }],
            }), encoding="utf-8")

            report = inspect(root, manifest_path, Path(tmp) / "inspection.json")
            self.assertEqual(report["files"][0]["rows"], 2)
            self.assertEqual(report["files"][0]["geo_metadata"], geo)
            height = next(column for column in report["files"][0]["columns"] if column["name"] == "height_m")
            self.assertEqual(height["row_group_statistics"][0]["min"], 8.2)

    def test_parquet_inspection_rejects_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "deu/global_buildings.parquet"
            data.parent.mkdir(parents=True)
            pq.write_table(pa.table({"id": [1]}), data)
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({
                "source": {"doi": "10.5281/zenodo.22671729", "version": "V2.0.0"},
                "member_integrity": "zip_crc32_verified",
                "members": [{"region": "deu", "filename": data.name, "sha256": "bad"}],
            }), encoding="utf-8")
            with self.assertRaisesRegex(InspectionError, "SHA-256"):
                inspect(root, manifest, root / "out.json")

    def test_outside_pilot_cannot_be_processed(self):
        with self.assertRaisesRegex(ValueError, "Unsupported pilot"):
            process(Path("missing"), Path("missing"), Path("unused"), ("esp",))


if __name__ == "__main__":
    unittest.main()
