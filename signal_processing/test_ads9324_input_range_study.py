import unittest

from ads9324_input_range_study import build_report


class Ads9324InputRangeStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build_report()

    def test_full_corner_matrix_and_status(self):
        self.assertEqual(self.report["status"], "passed")
        self.assertEqual(self.report["case_count"], 10368)
        self.assertTrue(all(self.report["acceptance_checks"].values()))

    def test_a2_adc_overrange_and_sensor_clipping_are_not_hidden(self):
        a2 = self.report["summary_by_variant"]["A2"]
        self.assertGreater(a2["sensor_output_clip_count"], 0)
        self.assertGreater(a2["adc_differential_overrange_count"], 0)
        self.assertGreater(a2["adc_common_mode_overrange_count"], 0)

    def test_a3_and_a4_fit_the_declared_adc_dc_limits(self):
        for variant in ("A3", "A4"):
            summary = self.report["summary_by_variant"][variant]
            self.assertEqual(summary["adc_differential_overrange_count"], 0)
            self.assertEqual(summary["adc_common_mode_overrange_count"], 0)
            self.assertEqual(summary["ainp_operating_voltage_violation_count"], 0)
            self.assertEqual(summary["ainm_operating_voltage_violation_count"], 0)

    def test_pin_voltage_limits_are_distinct_from_full_scale_and_common_mode(self):
        datasheet = self.report["datasheet"]
        self.assertEqual(datasheet["ads9324_single_ended_ainp_operating_voltage_v"], [-13.0, 13.0])
        self.assertEqual(datasheet["ads9324_single_ended_ainm_operating_voltage_v"], [-0.5, 0.5])
        self.assertEqual(datasheet["ads9324_single_ended_fsr_peak_v"], 5.0)
        self.assertEqual(datasheet["ads9324_single_ended_common_mode_limit_v"], 2.5)

    def test_a2_witness_keeps_temperature_and_polarity_context(self):
        witness = self.report["witnesses"]["a2_maximum_adc_differential"]
        self.assertEqual(witness["variant"], "A2")
        self.assertEqual(witness["field_polarity"], 1)
        self.assertEqual(witness["sensor_temperature_c"], 125.0)
        self.assertEqual(witness["magnet_temperature_c"], -40.0)

    def test_known_a2_failure_is_distinct_from_a3_a4_modeled_compliance(self):
        status = self.report["compliance_status_by_variant"]
        self.assertEqual(status["A2"], "fails_sensor_output_and_or_ADC_DC_compliance")
        self.assertEqual(status["A3"], "passes_declared_modelled_DC_limits")
        self.assertEqual(status["A4"], "passes_declared_modelled_DC_limits")

    def test_no_selection_or_physical_validation_is_claimed(self):
        self.assertEqual(self.report["candidate_status"], "no_sensor_suffix_or_ADC_range_selected")
        self.assertTrue(self.report["limitations"])
        self.assertTrue(self.report["design_decisions_not_made"])


if __name__ == "__main__":
    unittest.main()
