import unittest

from ads9324_static_dynamic_field_envelope_study import (
    AMBIENT_FIELD_MAGNITUDE_MT,
    THERMAL_COUPLING_POLICIES,
    build_report,
    compose_observed_field_mt,
    dynamic_field_upper_bound_by_sensor_mt,
    magnet_field_temperature_factor,
)


class StaticDynamicFieldEnvelopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build_report()

    def test_full_split_field_matrix_and_acceptance_status(self):
        self.assertEqual(self.report["status"], "passed")
        self.assertEqual(self.report["case_count"], 31_104)
        self.assertTrue(all(self.report["acceptance_checks"].values()))
        for summary in self.report["summary_by_variant"].values():
            self.assertEqual(summary["case_count"], 10_368)
            self.assertEqual(
                set(summary["thermal_coupling_policy_case_counts"]),
                set(THERMAL_COUPLING_POLICIES),
            )

    def test_static_dynamic_and_ambient_components_are_separate(self):
        factor = magnet_field_temperature_factor(-40.0, -0.0020)
        shared = compose_observed_field_mt(8.0, 0.4, 0.1, factor, THERMAL_COUPLING_POLICIES[0])
        bias_only = compose_observed_field_mt(8.0, 0.4, 0.1, factor, THERMAL_COUPLING_POLICIES[1])
        self.assertAlmostEqual(shared, (8.0 + 0.4) * factor + 0.1)
        self.assertAlmostEqual(bias_only, 8.0 * factor + 0.4 + 0.1)
        self.assertAlmostEqual(shared - bias_only, 0.4 * (factor - 1.0))

        shared_without_ambient = compose_observed_field_mt(
            8.0, 0.4, 0.0, factor, THERMAL_COUPLING_POLICIES[0]
        )
        self.assertAlmostEqual(shared - shared_without_ambient, AMBIENT_FIELD_MAGNITUDE_MT)

    def test_ambient_is_not_scaled_by_magnet_temperature_in_any_row(self):
        self.assertTrue(
            self.report["acceptance_checks"]["ambient_field_is_not_temperature_compensated"]
        )
        for row in self.report["cases"][::137]:
            if row["thermal_coupling_policy"] == THERMAL_COUPLING_POLICIES[0]:
                expected = (
                    (row["static_bias_mt"] + row["dynamic_string_field_mt"])
                    * row["magnet_field_temperature_factor"]
                    + row["ambient_field_mt"]
                )
            else:
                expected = (
                    row["static_bias_mt"] * row["magnet_field_temperature_factor"]
                    + row["dynamic_string_field_mt"]
                    + row["ambient_field_mt"]
                )
            self.assertAlmostEqual(row["observed_field_mt"], expected, places=12)

    def test_dynamic_bounds_match_the_stage2_spatial_stress_proxy(self):
        bounds = dynamic_field_upper_bound_by_sensor_mt()
        model = self.report["dynamic_field_model"]
        self.assertEqual(len(bounds), 9)
        self.assertEqual(bounds, model["maximum_dynamic_field_bound_by_sensor_mt"])
        self.assertGreater(max(bounds), 0.0)
        self.assertLess(max(bounds), 1.0)
        self.assertFalse(model["spatial_model_is_magnetostatic_field_map"])
        self.assertFalse(self.report["method"]["static_bias_is_spatially_resolved"])
        self.assertIn("uniform_signed_scalar", self.report["method"]["static_bias_spatial_model"])
        self.assertTrue(any("uniform signed static-bias scalar" in item for item in self.report["limitations"]))
        self.assertIn("not a waveform peak measurement", model["interpretation"])

    def test_legacy_unpartitioned_36mt_a2_clipping_witnesses_are_preserved(self):
        legacy = self.report["legacy_unpartitioned_36mt_stress"]
        self.assertEqual(legacy["case_count"], 10_368)
        self.assertEqual(legacy["field_stress_mt"], 36.0)
        self.assertGreater(legacy["a2_summary"]["sensor_output_clip_count"], 0)
        self.assertGreater(legacy["a2_summary"]["adc_differential_overrange_count"], 0)
        self.assertGreater(legacy["a2_summary"]["adc_common_mode_overrange_count"], 0)
        self.assertTrue(legacy["a2_witnesses"]["a2_sensor_low_clip"]["sensor_output_clipped"])
        self.assertTrue(
            legacy["a2_witnesses"]["a2_maximum_adc_differential"]["adc_differential_overrange"]
        )
        self.assertIn("not added to the new dynamic-string envelope", legacy["interpretation"])

    def test_new_field_envelope_does_not_inherit_the_old_36mt_total_field(self):
        maximum = self.report["dynamic_field_model"]["maximum_dynamic_field_bound_across_sensors_mt"]
        for summary in self.report["summary_by_variant"].values():
            self.assertLess(summary["maximum_absolute_observed_field_mt"], 36.0)
        self.assertLess(maximum, 1.0)

    def test_no_field_map_or_part_selection_is_claimed(self):
        self.assertEqual(self.report["candidate_status"], "no_sensor_suffix_or_ADC_input_range_selected")
        self.assertTrue(self.report["design_decisions_not_made"])
        self.assertTrue(self.report["limitations"])
        self.assertIn("No magnetostatic FEA", " ".join(self.report["design_decisions_not_made"]))
        self.assertIn("physical magnetic field map", self.report["report_status_interpretation"])


if __name__ == "__main__":
    unittest.main()
