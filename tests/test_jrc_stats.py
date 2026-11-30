import json
import unittest
from unittest.mock import patch

from pipelines.ingestion.fetch_jrc_nuts_stats import REGIONS, SourceError, build_dataset, fetch_region


def source_result(region):
    return {
        "cntr_code": region["country_code"],
        "nuts_level": region["nuts_level"],
        "nuts_id": region["nuts_id"],
        "nuts_name": region["pilot_name"],
        "admin_area_m2": 1000,
        "total_building_area_m2": 250,
        "avg_building_area_m2": 125,
        "median_building_area_m2": 100,
        "min_building_area_m2": 10,
        "max_building_area_m2": 300,
        "building_count": 2,
        "density_building_by_admin": 0.25,
        "calc_timestamp": "2026-05-26T00:00:00+00:00",
    }


class JrcRegionalStatisticsTests(unittest.TestCase):
    def test_region_response_identity_and_values_are_validated(self):
        class Response:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

            def read(self, _size):
                return json.dumps(source_result(REGIONS[1])).encode()

        with patch("pipelines.ingestion.fetch_jrc_nuts_stats.urllib.request.urlopen", return_value=Response()):
            result = fetch_region(REGIONS[1])
        self.assertEqual(result["nuts_id"], "ITC4")
        self.assertEqual(result["building_count"], 2)

    def test_region_response_with_mismatched_identifier_is_rejected(self):
        class Response:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

            def read(self, _size):
                data = source_result(REGIONS[1])
                data["nuts_id"] = "ITC"
                return json.dumps(data).encode()

        with patch("pipelines.ingestion.fetch_jrc_nuts_stats.urllib.request.urlopen", return_value=Response()):
            with self.assertRaisesRegex(SourceError, "identity"):
                fetch_region(REGIONS[1])

    def test_dataset_keeps_the_unmapped_oberland_pilot_unavailable(self):
        with patch(
            "pipelines.ingestion.fetch_jrc_nuts_stats.fetch_region",
            side_effect=[source_result(region) for region in REGIONS],
        ):
            result = build_dataset()
        self.assertEqual([region["nuts_id"] for region in result["regions"]], ["FRK", "ITC4", "PT11A", "RO121"])
        self.assertTrue(any("Oberland" in limitation for limitation in result["limitations"]))


if __name__ == "__main__":
    unittest.main()
