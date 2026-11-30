import unittest

from pipelines.energy.availability import plan_to_act_energy


def source_record(**overrides):
    record = {
        "building_id": "source-id-1",
        "pilot_region_id": "lombardia-it",
        "metric": "space_heating_final_energy",
        "value": 1200.0,
        "unit": "kWh/year",
        "source_dataset": "PLANtoACT",
        "source_release": "V2.0.0",
        "source_field": "final_energy_heating",
        "calibration_method": "region-documented-method",
    }
    return record | overrides


class PlanToActAvailabilityTests(unittest.TestCase):
    def test_missing_record_is_explicitly_unavailable(self):
        result = plan_to_act_energy(None)
        self.assertEqual((result.status, result.reason), ("unavailable", "no_source_record"))

    def test_record_outside_supported_pilots_is_unavailable(self):
        result = plan_to_act_energy(source_record(pilot_region_id="madrid-es"))
        self.assertEqual(result.status, "unavailable")
        self.assertEqual(result.reason, "outside_supported_pilot")
        self.assertIsNone(result.value)

    def test_missing_calibration_provenance_is_unavailable(self):
        result = plan_to_act_energy(source_record(calibration_method=None))
        self.assertEqual(result.reason, "incomplete_source_provenance")

    def test_other_releases_are_unavailable(self):
        result = plan_to_act_energy(source_record(source_release="V1.0.0"))
        self.assertEqual(result.reason, "unsupported_source_release")

    def test_only_complete_supported_records_are_exposed(self):
        result = plan_to_act_energy(source_record())
        self.assertEqual(result.status, "available")
        self.assertEqual(result.value, 1200.0)
        self.assertEqual(result.evidence, "statistically_calibrated")
        self.assertEqual(result.source_release, "V2.0.0")

    def test_invalid_values_are_unavailable(self):
        for value in (True, float("nan"), float("inf"), -1, "1200"):
            with self.subTest(value=value):
                result = plan_to_act_energy(source_record(value=value))
                self.assertEqual(result.reason, "invalid_source_value")
                self.assertIsNone(result.value)


if __name__ == "__main__":
    unittest.main()
